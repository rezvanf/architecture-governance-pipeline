"""Phase 1 — Intent ingestion and parsing.

Turns a Markdown (or plain-text) design proposal into ``DesignMetadata``.
This is deliberately heuristic and dependency-free; it can later be replaced
or augmented by an LLM extraction step that emits the same schema.
"""
from __future__ import annotations

import re
from pathlib import Path

from ..models import DataFlow, DesignMetadata, Resource
from .catalog import GOAL_HEADINGS, PARAM_HEADINGS, RESOURCE_KEYWORDS

_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
_BULLET = re.compile(r"^\s*(?:[-*+]|\d+\.)\s+(.*)$")
_KV = re.compile(r"^\**([A-Za-z][\w /-]{1,40}?)\**\s*:\s*\**\s*(.+)$")
_ARROW = re.compile(r"\s*(?:->|→|=>)\s*")
_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+|\n")
_COMPILED = {t: [re.compile(p, re.I) for p in pats] for t, pats in RESOURCE_KEYWORDS.items()}
_COMMENT = re.compile(r"<!--.*?-->", re.S)


def strip_comments(text: str) -> str:
    """Remove HTML comments, so template guidance never counts as design content."""
    return _COMMENT.sub("", text)


def _clean(s: str) -> str:
    return re.sub(r"[*_`]", "", s).strip()


def _split_sections(text: str) -> tuple[str, dict[str, str]]:
    title, current, sections = "", "preamble", {"preamble": []}
    for line in text.splitlines():
        m = _HEADING.match(line)
        if m:
            heading = _clean(m.group(2))
            if not title and len(m.group(1)) == 1:
                title = heading
            current = heading
            sections.setdefault(current, [])
        else:
            sections[current].append(line)
    out = {k: "\n".join(v).strip() for k, v in sections.items()}
    out = {k: v for k, v in out.items() if v}
    if not title:
        first = next((l for l in text.splitlines() if l.strip()), "Untitled design")
        title = _clean(first)[:120]
    return title, out


def _extract_resources(text: str) -> list[Resource]:
    sentences = [s.strip() for s in _SENT_SPLIT.split(text) if s.strip()]
    found: dict[str, Resource] = {}
    for sent in sentences:
        for rtype, patterns in _COMPILED.items():
            if any(p.search(sent) for p in patterns):
                found.setdefault(rtype, Resource(rtype)).mentions.append(_clean(sent)[:300])
    return sorted(found.values(), key=lambda r: r.type)


def _extract_flows(text: str) -> list[DataFlow]:
    """Find arrow chains such as ``Users -> CloudFront -> ALB: HTTPS traffic``."""
    flows: list[DataFlow] = []
    for line in text.splitlines():
        body = _clean(_BULLET.sub(r"\1", line))
        arrows = [m.start() for m in _ARROW.finditer(body)]
        if not arrows:
            continue
        first, last = arrows[0], arrows[-1]
        pre = body.rfind(":", 0, first)          # "Ingest: A -> B"  -> drop label
        post = body.find(":", last)              # "A -> B: description"
        chain = body[pre + 1 if pre != -1 else 0: post if post != -1 else None]
        desc = body[post + 1:].strip() if post != -1 else ""
        nodes = [n.strip(" .") for n in _ARROW.split(chain) if n.strip(" .")]
        flows += [DataFlow(a, b, desc) for a, b in zip(nodes, nodes[1:])]
    return flows


def _extract_goals(sections: dict[str, str]) -> list[str]:
    goals = []
    for heading, body in sections.items():
        if any(k in heading.lower() for k in GOAL_HEADINGS):
            goals += [_clean(m.group(1)) for l in body.splitlines() if (m := _BULLET.match(l))]
    return goals


def _extract_parameters(sections: dict[str, str]) -> dict[str, str]:
    params: dict[str, str] = {}
    for heading, body in sections.items():
        if not any(k in heading.lower() for k in PARAM_HEADINGS):
            continue
        for line in body.splitlines():
            line = _BULLET.sub(r"\1", line).strip()
            if line.startswith("|"):  # markdown table row: | Key | Value |
                cells = [c.strip() for c in line.strip("|").split("|")]
                if len(cells) >= 2 and not set(cells[0]) <= set("-: ") and cells[0].lower() not in ("key", "parameter"):
                    params[_clean(cells[0]).lower()] = _clean(cells[1])
                continue
            m = _KV.match(line)
            if m:
                params[_clean(m.group(1)).lower()] = _clean(m.group(2))
    return params


def parse_markdown(text: str, source_file: str = "<string>") -> DesignMetadata:
    text = strip_comments(text)
    title, sections = _split_sections(text)
    return DesignMetadata(
        title=title,
        source_file=source_file,
        sections=sections,
        resources=_extract_resources(text),
        data_flows=_extract_flows(text),
        goals=_extract_goals(sections),
        parameters=_extract_parameters(sections),
        raw_text=text,
    )


def parse_design(path: str | Path) -> DesignMetadata:
    p = Path(path)
    return parse_markdown(p.read_text(encoding="utf-8"), source_file=str(p))
