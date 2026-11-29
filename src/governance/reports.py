"""Markdown rendering for command results."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


def _fence(text: str) -> str:
    fence = "````" if "```" in text else "```"
    return f"{fence}text\n{text.rstrip()}\n{fence}"


def mcp_check_markdown(servers: list[dict[str, Any]], query: str | None, pillar: str | None) -> str:
    """Render ``govern mcp-check`` results.

    Each server dict: name, transport, endpoint, ok, error, tools [{name, params:[(name, type, required)],
    description}], configured_tool, resolved_tool, arguments, results [{reference, text}].
    """
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = ["# AWS MCP connection check", "", f"Run: {now}"]
    if query:
        lines.append(f"Query: **{query}** · pillar: **{pillar}**")
    lines += ["", "## Summary", "", "| Server | Transport | Connected | Tools | Configured tool | Results |",
              "|---|---|---|---|---|---|"]
    for s in servers:
        lines.append(
            f"| {s['name']} | {s['transport']} | {'yes' if s['ok'] else 'no'} | {len(s.get('tools', []))} "
            f"| `{s.get('configured_tool') or '-'}` → {('`' + s['resolved_tool'] + '`') if s.get('resolved_tool') else 'not found'} "
            f"| {len(s.get('results', [])) if query else '-'} |")

    for s in servers:
        lines += ["", f"## {s['name']}", "", f"- Transport: `{s['transport']}`", f"- Endpoint: `{s['endpoint']}`"]
        if not s["ok"]:
            lines += [f"- **Connection failed:** `{s['error']}`"]
            continue
        lines += ["", "### Tools", "", "| Tool | Parameters (* required) | Description |", "|---|---|---|"]
        for t in s.get("tools", []):
            params = ", ".join(f"`{n}{'*' if req else ''}`: {typ}" for n, typ, req in t["params"]) or "—"
            desc = (t.get("description") or "").strip().splitlines()[0:1]
            desc_text = (desc[0][:160] if desc else "").replace("|", "\\|")
            lines.append(f"| `{t['name']}` | {params} | {desc_text} |")
        if query:
            lines += ["", "### Query", "", f"Arguments sent to `{s.get('resolved_tool')}`:", "",
                      _fence(repr(s.get("arguments", {})))]
            results = s.get("results", [])
            if not results:
                lines += ["", "_No results returned._"]
            for i, r in enumerate(results, 1):
                ref = r.get("reference")
                title = f"[{ref}]({ref})" if ref else "Search result"
                lines += ["", f"#### {i}. {title}", "", _fence(r["text"])]
    return "\n".join(lines) + "\n"
