"""AWS Config conformance packs, linked to Well-Architected (and other) control IDs.

Three steps:

* ``sync``    — download each enabled pack's template (for Terraform to deploy) and
  build ``config/conformance-mapping.json`` from the AWS docs tables that map each
  Config rule to framework controls, e.g. ``s3-bucket-public-read-prohibited -> SEC-3``.
* ``collect`` — read live compliance results from AWS Config with boto3 into a JSON
  snapshot (needs AWS credentials with config:Describe*/Get* permissions).
* ``report``  — turn a snapshot into a Markdown/JSON report grouped by
  Well-Architected question, so results from every pack line up with the
  ``well_architected`` IDs on your custom rules.
"""
from __future__ import annotations

import json
import re
import urllib.request
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import yaml

_LINK = re.compile(r"\[([a-z0-9][a-z0-9-]*)\]\(")
_SUFFIX = re.compile(r"-conformance-pack-[a-z0-9]+$")
WA_PREFIX = re.compile(r"^(SEC|REL|OPS|PERF|COST|SUS)-\d+$")


@dataclass
class Pack:
    id: str
    title: str
    template: str
    framework: str = ""
    mapping_page: str = ""
    enabled: bool = True


def load_packs(path: str | Path) -> tuple[list[Pack], dict[str, str]]:
    cfg = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    packs = [Pack(**p) for p in cfg.get("packs", [])]
    return packs, {"template_source": cfg.get("template_source", ""), "docs_source": cfg.get("docs_source", "")}


# ---------------------------------------------------------------- sync

def parse_mapping_markdown(md: str) -> tuple[dict[str, list[str]], dict[str, str]]:
    """Parse an AWS 'Operational Best Practices' docs page (markdown version).

    Returns ({config_rule: [control_id, ...]}, {control_id: description}).
    """
    rules: dict[str, list[str]] = defaultdict(list)
    controls: dict[str, str] = {}
    for line in md.splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 3 or set(cells[0]) <= set("- :") or cells[0].lower() == "control id":
            continue
        control, desc, rule_cell = cells[0], cells[1], cells[2]
        names = _LINK.findall(rule_cell)
        if not control or not names:
            continue
        controls.setdefault(control, desc[:300])
        for n in names:
            if control not in rules[n]:
                rules[n].append(control)
    return dict(rules), controls


def _http_get(url: str, timeout: float = 60) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "architecture-governance-pipeline"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 (fixed https sources)
        return r.read().decode("utf-8")


def sync(config_path: str | Path, templates_dir: str | Path, mapping_out: str | Path,
         fetch: Callable[[str], str] = _http_get) -> dict[str, Any]:
    packs, src = load_packs(config_path)
    tdir = Path(templates_dir)
    tdir.mkdir(parents=True, exist_ok=True)
    mapping: dict[str, Any] = {"synced_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                               "frameworks": {}, "packs": {}}
    status: dict[str, Any] = {"templates": [], "mappings": [], "errors": [], "mapping_written": False}
    for p in [p for p in packs if p.enabled]:
        url = src["template_source"] + p.template
        try:
            text = fetch(url)
            yaml.safe_load(text)  # must be valid YAML
            (tdir / f"{p.id}.yaml").write_text(text, encoding="utf-8")
            status["templates"].append(p.id)
            mapping["packs"][p.id] = {"title": p.title, "template": url}
        except Exception as exc:
            status["errors"].append(f"{p.id}: template {url}: {type(exc).__name__}: {exc}")
        if p.mapping_page and p.framework:
            murl = src["docs_source"] + p.mapping_page + ".md"
            try:
                rules, controls = parse_mapping_markdown(fetch(murl))
                if not rules:
                    raise ValueError("no mapping rows found")
                fw = mapping["frameworks"].setdefault(p.framework, {"rules": {}, "controls": {}, "sources": []})
                for r, cs in rules.items():
                    fw["rules"].setdefault(r, [])
                    fw["rules"][r] += [c for c in cs if c not in fw["rules"][r]]
                fw["controls"].update(controls)
                fw["sources"].append(murl)
                status["mappings"].append(f"{p.id}: {len(rules)} rules -> {len(controls)} controls")
            except Exception as exc:
                status["errors"].append(f"{p.id}: mapping {murl}: {type(exc).__name__}: {exc}")
    if mapping["frameworks"]:  # never replace a good mapping with an empty one after a failed sync
        Path(mapping_out).write_text(json.dumps(mapping, indent=2, sort_keys=True), encoding="utf-8")
        status["mapping_written"] = True
    return status


# ---------------------------------------------------------------- collect

def base_rule_name(name: str) -> str:
    """'s3-bucket-public-read-prohibited-conformance-pack-ab12cd' -> 's3-bucket-public-read-prohibited'"""
    return _SUFFIX.sub("", name)


def collect(client: Any, pack_names: list[str] | None = None) -> dict[str, Any]:
    """Read compliance results for deployed conformance packs. ``client`` is boto3 ``config``."""
    names = pack_names or [p["ConformancePackName"] for page in _pages(client.describe_conformance_packs, "ConformancePackDetails") for p in page]
    snapshot = {"collected_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "packs": []}
    for name in names:
        results = [r for page in _pages(client.get_conformance_pack_compliance_details,
                                        "ConformancePackRuleEvaluationResults", ConformancePackName=name) for r in page]
        rule_names = sorted({r["EvaluationResultIdentifier"]["EvaluationResultQualifier"]["ConfigRuleName"] for r in results})
        sources: dict[str, str] = {}
        for i in range(0, len(rule_names), 25):
            for rule in client.describe_config_rules(ConfigRuleNames=rule_names[i:i + 25]).get("ConfigRules", []):
                sources[rule["ConfigRuleName"]] = rule.get("Source", {}).get("SourceIdentifier", "")
        by_rule: dict[str, list[dict[str, str]]] = defaultdict(list)
        for r in results:
            q = r["EvaluationResultIdentifier"]["EvaluationResultQualifier"]
            by_rule[q["ConfigRuleName"]].append({"resource_type": q.get("ResourceType", ""), "resource_id": q.get("ResourceId", ""),
                                                 "compliance": r.get("ComplianceType", ""), "annotation": r.get("Annotation", "")})
        snapshot["packs"].append({"name": name, "rules": [
            {"rule": n, "source_identifier": sources.get(n, ""), "results": by_rule[n]} for n in rule_names]})
    return snapshot


def _pages(method: Callable[..., dict], key: str, **kwargs: Any):
    token = None
    while True:
        resp = method(**kwargs, **({"NextToken": token} if token else {}))
        yield resp.get(key, [])
        token = resp.get("NextToken")
        if not token:
            return


# ---------------------------------------------------------------- report

def controls_for(rule_name: str, source_identifier: str, mapping: dict[str, Any], framework: str) -> list[str]:
    rules = mapping.get("frameworks", {}).get(framework, {}).get("rules", {})
    for key in (base_rule_name(rule_name), source_identifier.lower().replace("_", "-")):
        if key and key in rules:
            return rules[key]
    return []


def build_report(snapshot: dict[str, Any], mapping: dict[str, Any], framework: str = "well-architected") -> dict[str, Any]:
    packs_summary, by_control, unmapped = [], defaultdict(lambda: {"rules": set(), "resources": set()}), set()
    for pack in snapshot.get("packs", []):
        counts = defaultdict(int)
        for rule in pack["rules"]:
            failing = [r for r in rule["results"] if r["compliance"] == "NON_COMPLIANT"]
            counts["rules_total"] += 1
            counts["rules_non_compliant"] += bool(failing)
            counts["resources_non_compliant"] += len(failing)
            if not failing:
                continue
            controls = controls_for(rule["rule"], rule.get("source_identifier", ""), mapping, framework)
            if not controls:
                unmapped.add(base_rule_name(rule["rule"]))
            for c in controls:
                by_control[c]["rules"].add(base_rule_name(rule["rule"]))
                by_control[c]["resources"].update(f"{r['resource_type']}:{r['resource_id']}" for r in failing)
        packs_summary.append({"pack": pack["name"], **counts})
    descriptions = mapping.get("frameworks", {}).get(framework, {}).get("controls", {})

    def order(c: str) -> tuple:
        m = re.match(r"([A-Z]+)-(\d+)$", c)
        return (m.group(1), int(m.group(2))) if m else (c, 0)

    return {
        "collected_at": snapshot.get("collected_at", ""),
        "framework": framework,
        "packs": packs_summary,
        "controls": [{"control": c, "description": descriptions.get(c, ""),
                      "failing_rules": sorted(v["rules"]), "non_compliant_resources": sorted(v["resources"])}
                     for c, v in sorted(by_control.items(), key=lambda kv: order(kv[0]))],
        "unmapped_failing_rules": sorted(unmapped),
    }


def report_markdown(report: dict[str, Any]) -> str:
    fw = report["framework"]
    title = "Well-Architected" if fw == "well-architected" else fw
    lines = [f"# Conformance pack compliance by {title} question", "",
             f"Collected: {report['collected_at'] or 'unknown'}", "", "## Packs", "",
             "| Pack | Rules | Non-compliant rules | Non-compliant resources |", "|---|---|---|---|"]
    for p in report["packs"]:
        lines.append(f"| {p['pack']} | {p.get('rules_total', 0)} | {p.get('rules_non_compliant', 0)} | {p.get('resources_non_compliant', 0)} |")
    lines += ["", f"## By {title} question", ""]
    if not report["controls"]:
        lines.append("_No non-compliant rules mapped to this framework._")
    else:
        lines += ["| ID | Question | Failing Config rules | Non-compliant resources |", "|---|---|---|---|"]
        for c in report["controls"]:
            q = c["description"].split("?")[0] + "?" if "?" in c["description"] else c["description"][:120]
            lines.append(f"| **{c['control']}** | {q.replace('|', '/')} | {', '.join('`' + r + '`' for r in c['failing_rules'])} "
                         f"| {len(c['non_compliant_resources'])} |")
    if report["unmapped_failing_rules"]:
        lines += ["", "## Failing rules with no mapping", "",
                  "These rules failed but have no entry in the mapping (run `govern conformance sync`, or they belong "
                  "to a pack with no control table).", ""]
        lines += [f"- `{r}`" for r in report["unmapped_failing_rules"]]
    return "\n".join(lines) + "\n"
