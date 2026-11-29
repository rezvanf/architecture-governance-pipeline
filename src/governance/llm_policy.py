"""Data-classification gate for sending designs to an LLM provider."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

from .models import DesignMetadata


@dataclass
class PolicyDecision:
    allowed: bool
    classification: str
    reason: str


def design_classification(design: DesignMetadata, default: str = "unclassified") -> str:
    raw = (design.parameters.get("classification") or design.parameters.get("data classification") or "").strip()
    return raw.split()[0].strip(".,;").lower() if raw else default


def check(design: DesignMetadata, provider: str, policy_path: str | Path) -> PolicyDecision:
    p = Path(policy_path)
    if not p.exists():
        return PolicyDecision(False, "?", f"LLM policy {p} not found; refusing to send the design anywhere.")
    policy = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    cls = design_classification(design, policy.get("default_classification", "unclassified"))
    allowed = [c.lower() for c in (policy.get("providers", {}) or {}).get(provider, [])]
    if cls in allowed:
        return PolicyDecision(True, cls, f"'{cls}' designs may be sent to {provider}.")
    hint = ("Add '- **Classification:** <level>' to the design's overview. " if cls == "unclassified" else "")
    return PolicyDecision(False, cls, f"Design is '{cls}'; {provider} accepts only: {', '.join(allowed) or 'nothing'}. "
                                      f"{hint}Policy: {p}")
