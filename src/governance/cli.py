"""Command-line entry point: ``govern <command>``."""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from pathlib import Path

from .analysis import AggregationLayer, LLMEvaluator, RulesRepository, analyze
from .analysis.evaluator import ClaudeCodeError
from .analysis.aggregator import MCPServerSource, load_server_configs, map_arguments, resolve_tool
from . import terraform
from .audit import detect_drift
from .ingestion import check_template, parse_design
from .models import Pillar
from .policy import validate_plan, write_policies

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RULES = ROOT / "rules" / "custom"
DEFAULT_CONFIG = ROOT / "config" / "aggregator.yaml"
DEFAULT_LLM_POLICY = ROOT / "config" / "llm-policy.yaml"
DEFAULT_PACKS = ROOT / "config" / "conformance-packs.yaml"
DEFAULT_MAPPING = ROOT / "config" / "conformance-mapping.json"
DEFAULT_TEMPLATES = ROOT / "infra" / "conformance-packs" / "templates"


def _emit(data, out: str | None) -> None:
    text = json.dumps(data, indent=2, default=str)
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(text, encoding="utf-8")
        print(f"Wrote {out}", file=sys.stderr)
    else:
        print(text)


def _root_cause(exc: BaseException) -> BaseException:
    """Unwrap anyio/asyncio ExceptionGroups so the real error is shown."""
    while getattr(exc, "exceptions", None):
        exc = exc.exceptions[0]
    return exc


def _pillars(arg: str | None) -> list[Pillar] | None:
    return [Pillar(p.strip()) for p in arg.split(",")] if arg else None


def cmd_ingest(a) -> int:
    design = parse_design(a.design)
    issues = check_template(design)
    for issue in issues:
        print(f"{a.design}: {issue}", file=sys.stderr)
    _emit(design.to_dict(), a.output)
    if a.strict and any(i.level == "error" for i in issues):
        print("Design does not follow templates/design-template.md (--strict).", file=sys.stderr)
        return 1
    return 0


def cmd_analyze(a) -> int:
    repo = RulesRepository.load(a.rules)
    design = parse_design(a.design)
    llm = None
    if a.llm:
        from . import llm_policy
        decision = llm_policy.check(design, a.llm_provider, a.llm_policy)
        if not decision.allowed:
            print(f"Not sent to the LLM: {decision.reason}", file=sys.stderr)
            print("Run without --llm to check the design against your rules only.", file=sys.stderr)
            return 3
        from .analysis.evaluator import make_client
        if a.llm_provider == "anthropic-api" and not os.environ.get("ANTHROPIC_API_KEY"):
            print("--llm-provider anthropic-api needs ANTHROPIC_API_KEY set in your environment.", file=sys.stderr)
            return 2
        try:
            client = make_client(a.llm_provider, a.model)
        except ImportError:
            print("--llm-provider anthropic-api needs the Anthropic SDK: run `uv sync --extra llm`.", file=sys.stderr)
            return 2
        except ClaudeCodeError as exc:
            print(str(exc), file=sys.stderr)
            return 2
        agg = AggregationLayer.from_config(a.config, repo, live=not a.offline)
        llm = LLMEvaluator(client, agg, pillars=_pillars(a.pillars))
    try:
        profile = analyze(design, repo, llm)
    except ClaudeCodeError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    _emit(profile.to_dict(), a.output)
    return 0 if profile.passed else 1


def cmd_baseline(a) -> int:
    repo = RulesRepository.load(a.rules)
    design = parse_design(a.design)
    types = set(a.topics.split(",")) if a.topics else design.resource_types()
    agg = AggregationLayer.from_config(a.config, repo, live=not a.offline)
    print(agg.dump(types, _pillars(a.pillars)))
    return 0


def cmd_mcp_check(a) -> int:
    """Connect to each configured MCP server, list its tools, optionally run one query."""
    servers, timeout = load_server_configs(a.config)
    if a.server:
        servers = [s for s in servers if s.name == a.server]
    elif not a.all:
        servers = [s for s in servers if s.enabled]
    if not servers:
        print("No matching MCP servers in config (use --all to include disabled ones).")
        return 1
    failed, report = 0, []
    for cfg in servers:
        where = cfg.url if cfg.transport == "http" else " ".join([cfg.command, *cfg.args])
        entry = {"name": cfg.name, "transport": cfg.transport, "endpoint": where, "ok": False,
                 "error": "", "tools": [], "configured_tool": cfg.tool, "resolved_tool": None,
                 "arguments": {}, "results": []}
        report.append(entry)
        print(f"\n== {cfg.name} ({cfg.transport}: {where})")
        src = MCPServerSource(cfg, timeout)
        try:
            tools = src.list_tools()
        except Exception as exc:
            failed += 1
            root = _root_cause(exc)
            entry["error"] = f"{type(root).__name__}: {root}"
            print(f"   FAILED to connect: {entry['error']}")
            continue
        entry["ok"] = True
        for t in tools:
            entry["tools"].append({"name": t.name, "description": t.description, "params": [
                (k, v.get("type", "?"), k in t.required) for k, v in t.properties.items()]})
            params = ", ".join(f"{k}{'*' if k in t.required else ''}:{v.get('type', '?')}" for k, v in t.properties.items())
            print(f"   - {t.name}({params})")
        chosen = resolve_tool(cfg.tool, tools)
        entry["resolved_tool"] = chosen.name if chosen else None
        print(f"   configured tool {cfg.tool!r} -> {chosen.name if chosen else 'NOT FOUND'}")
        if chosen and a.query:
            pillar = Pillar(a.pillar)
            qtext = cfg.query.format(pillar=pillar.value.replace("_", " "), topic=a.query)
            entry["arguments"] = map_arguments(src._render(pillar, a.query, qtext), chosen, qtext)
            print(f"   arguments: {entry['arguments']}")
            results = src.query(pillar, a.query)
            entry["results"] = [{"reference": g.reference, "text": g.text} for g in results]
            if not results:
                failed += 1
                print("   query returned nothing (see warnings above)")
            for g in results:
                print(f"   --- {g.reference or 'search result'} ({len(g.text)} chars)")
                print("   " + g.text[:800].replace("\n", "\n   "))
    if a.output:
        from .reports import mcp_check_markdown
        out = Path(a.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(mcp_check_markdown(report, a.query, a.pillar if a.query else None), encoding="utf-8")
        print(f"\nWrote {out}")
    return 1 if failed else 0


def cmd_policies(a) -> int:
    for f in write_policies(RulesRepository.load(a.rules).rules, a.output):
        print(f"Wrote {f}")
    return 0


def cmd_validate(a) -> int:
    result = validate_plan(terraform.load(a.plan), RulesRepository.load(a.rules).rules)
    _emit({"plan": a.plan, "passed": result.passed, "violations": [v.to_dict() for v in result.violations],
           "unverified": result.unverified}, a.output)
    return 0 if result.passed else 1


def cmd_drift(a) -> int:
    report = detect_drift(terraform.load(a.baseline), terraform.load(a.live), RulesRepository.load(a.rules).rules)
    _emit(report.to_dict(), a.output)
    return 0 if report.clean else 1


def cmd_conformance(a) -> int:
    from . import conformance as cp
    if a.action == "sync":
        status = cp.sync(a.packs, a.templates, a.mapping)
        for t in status["templates"]:
            print(f"template  ok   {t}")
        for m in status["mappings"]:
            print(f"mapping   ok   {m}")
        for e in status["errors"]:
            print(f"ERROR          {e}")
        if status["mapping_written"]:
            print(f"Wrote {a.mapping}")
        else:
            print(f"Mapping not written (no mapping page could be read); kept any existing {a.mapping}")
        if status["templates"]:
            print(f"Templates in {a.templates}")
        return 1 if status["errors"] else 0
    if a.action == "collect":
        try:
            import boto3
        except ImportError:
            print("collect needs boto3: run `uv sync --extra aws`.", file=sys.stderr)
            return 2
        client = boto3.client("config", region_name=a.region) if a.region else boto3.client("config")
        _emit(cp.collect(client, a.pack or None), a.output)
        return 0
    # report
    snapshot = json.loads(Path(a.snapshot).read_text(encoding="utf-8"))
    mapping = json.loads(Path(a.mapping).read_text(encoding="utf-8")) if Path(a.mapping).exists() else {}
    if not mapping.get("frameworks"):
        print(f"Note: {a.mapping} not found; run `govern conformance sync` to link results to control IDs.", file=sys.stderr)
    report = cp.build_report(snapshot, mapping, a.framework)
    if a.output and a.output.endswith(".md"):
        Path(a.output).parent.mkdir(parents=True, exist_ok=True)
        Path(a.output).write_text(cp.report_markdown(report), encoding="utf-8")
        print(f"Wrote {a.output}", file=sys.stderr)
    elif a.output:
        _emit(report, a.output)
    else:
        print(cp.report_markdown(report))
    return 1 if report["controls"] or report["unmapped_failing_rules"] else 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="govern", description="Automated Architecture Governance Pipeline")
    p.add_argument("--rules", default=str(DEFAULT_RULES), help="custom rules directory")
    p.add_argument("--config", default=str(DEFAULT_CONFIG), help="aggregator config (MCP servers)")
    p.add_argument("-v", "--verbose", action="store_true", help="show MCP warnings and info logs")
    sub = p.add_subparsers(dest="command", required=True)
    pillar_help = "comma-separated pillars to query, e.g. security,reliability (default: all)"

    s = sub.add_parser("ingest", help="Phase 1: parse a design into metadata")
    s.add_argument("design"); s.add_argument("-o", "--output")
    s.add_argument("--strict", action="store_true",
                   help="exit 1 if the design doesn't follow templates/design-template.md")
    s.set_defaults(fn=cmd_ingest)

    s = sub.add_parser("analyze", help="Phase 2: generate a risk profile")
    s.add_argument("design"); s.add_argument("-o", "--output")
    s.add_argument("--llm", action="store_true", help="also run the LLM evaluator")
    s.add_argument("--llm-provider", choices=["claude-code", "anthropic-api"],
                   default=os.environ.get("GOVERN_LLM_PROVIDER", "claude-code"),
                   help="claude-code: your Claude Code login, e.g. Pro (default); anthropic-api: ANTHROPIC_API_KEY")
    s.add_argument("--model", help="model name or alias, e.g. sonnet (default: $GOVERN_LLM_MODEL or provider default)")
    s.add_argument("--offline", action="store_true", help="don't query live MCP servers")
    s.add_argument("--pillars", help=pillar_help)
    s.add_argument("--llm-policy", default=str(DEFAULT_LLM_POLICY),
                   help="which design classifications may go to which provider (default: config/llm-policy.yaml)")
    s.set_defaults(fn=cmd_analyze)

    s = sub.add_parser("baseline", help="Phase 2: show the aggregated baseline (custom rules + live MCP)")
    s.add_argument("design")
    s.add_argument("--offline", action="store_true", help="custom rules only")
    s.add_argument("--pillars", help=pillar_help)
    s.add_argument("--topics", help="override resource types, e.g. rds,s3")
    s.set_defaults(fn=cmd_baseline)

    s = sub.add_parser("mcp-check", help="Test connections to the configured AWS MCP servers")
    s.add_argument("--server", help="only this server (by name)")
    s.add_argument("--all", action="store_true", help="include disabled servers")
    s.add_argument("--query", metavar="TOPIC", help="also run a live query for this topic, e.g. rds")
    s.add_argument("--pillar", default="security", help="pillar for --query (default: security)")
    s.add_argument("-o", "--output", help="also save the results as a Markdown report, e.g. reports/mcp-check.md")
    s.set_defaults(fn=cmd_mcp_check)

    s = sub.add_parser("policies", help="Phase 3: generate OPA/Conftest policies for Terraform plans")
    s.add_argument("-o", "--output", default="policies"); s.set_defaults(fn=cmd_policies)

    s = sub.add_parser("validate", help="Phase 3: test a Terraform plan (terraform show -json) against the rules")
    s.add_argument("plan", help="plan JSON from: terraform show -json plan.out > plan.json"); s.add_argument("-o", "--output"); s.set_defaults(fn=cmd_validate)

    s = sub.add_parser("conformance", help="Phase 4: AWS Config conformance packs linked to Well-Architected IDs")
    s.add_argument("action", choices=["sync", "collect", "report"],
                   help="sync: fetch templates + mapping; collect: read AWS Config results; report: summarise a snapshot")
    s.add_argument("snapshot", nargs="?", help="report: snapshot JSON from `collect`")
    s.add_argument("--packs", default=str(DEFAULT_PACKS), help="pack list (default: config/conformance-packs.yaml)")
    s.add_argument("--mapping", default=str(DEFAULT_MAPPING), help="rule-to-control mapping JSON")
    s.add_argument("--templates", default=str(DEFAULT_TEMPLATES), help="sync: where to write templates")
    s.add_argument("--framework", default="well-architected", help="report: framework to group by, e.g. ncsc-caf")
    s.add_argument("--pack", action="append", help="collect: only these deployed pack names (repeatable)")
    s.add_argument("--region", help="collect: AWS region (default: your AWS config)")
    s.add_argument("-o", "--output", help="collect: JSON file; report: .md or .json file")
    s.set_defaults(fn=cmd_conformance)

    s = sub.add_parser("drift", help="Phase 4: compare live Terraform state with the approved baseline")
    s.add_argument("baseline", help="approved plan JSON or state JSON")
    s.add_argument("live", help="current state JSON after refresh: terraform show -json"); s.add_argument("-o", "--output"); s.set_defaults(fn=cmd_drift)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING, format="%(levelname)s %(message)s")
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
