"""Phase 4 — Continuous runtime auditing (Terraform).

* Baseline = the approved plan (``terraform show -json plan.out``) or the state
  right after the approved apply.
* Live = current state, read without writing state (ADR-0003)::

      terraform plan -refresh-only -out drift.out
      terraform show -json drift.out > live.json

Two kinds of finding:
* **policy violations**: a live resource now breaks a rule (compliance risk);
* **config drift**: a governed attribute differs from the baseline, a resource
  disappeared, or a governed resource exists that is not in the approved baseline.

Terraform's own ``plan -refresh-only`` shows *all* drift. This report focuses on
the attributes your rules care about.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from ..analysis.rules_repo import Rule
from ..checks import MISSING, get_path
from ..policy.validator import Violation, validate_resources
from ..terraform import Resource


@dataclass
class DriftItem:
    address: str
    tf_type: str
    attribute: str
    expected: Any
    actual: Any
    kind: str  # "changed" | "missing_resource" | "not_in_baseline"


@dataclass
class DriftReport:
    config_drift: list[DriftItem] = field(default_factory=list)
    policy_violations: list[Violation] = field(default_factory=list)

    @property
    def clean(self) -> bool:
        return not self.config_drift and not self.policy_violations

    def to_dict(self) -> dict[str, Any]:
        return {
            "clean": self.clean,
            "config_drift": [asdict(d) for d in self.config_drift],
            "policy_violations": [v.to_dict() for v in self.policy_violations],
        }


def detect_drift(baseline: dict[str, Resource], live: dict[str, Resource], rules: list[Rule]) -> DriftReport:
    report = DriftReport(policy_violations=validate_resources(live, rules).violations)
    governed: dict[str, set[str]] = {}
    for r in rules:
        for c in r.checks:
            governed.setdefault(c.tf_type, set())
            if c.attribute:
                governed[c.tf_type].add(c.attribute)
            if c.companion:
                governed.setdefault(c.companion, set())

    for addr, res in baseline.items():
        if addr not in live:
            report.config_drift.append(DriftItem(addr, res.type, "*", "present", None, "missing_resource"))
            continue
        for attr in sorted(governed.get(res.type, ())):
            exp = get_path(res.values, attr)
            act = get_path(live[addr].values, attr)
            if exp is not MISSING and exp != act:
                report.config_drift.append(DriftItem(addr, res.type, attr, exp, None if act is MISSING else act, "changed"))
    for addr, res in live.items():
        if addr not in baseline and res.type in governed:
            report.config_drift.append(DriftItem(addr, res.type, "*", None, "present", "not_in_baseline"))
    return report
