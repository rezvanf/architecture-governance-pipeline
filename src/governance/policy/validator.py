"""Phase 3 — Pre-deployment testing of a Terraform plan.

Built-in validator that evaluates rule checks against ``terraform show -json``
output, so the pipeline works without OPA installed. In CI you can also run
the generated Rego with Conftest::

    terraform plan -out plan.out && terraform show -json plan.out > plan.json
    conftest test plan.json --policy policies/opa
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from ..analysis.rules_repo import Rule
from ..checks import UNKNOWN, evaluate
from ..terraform import Resource


@dataclass
class Violation:
    rule_id: str
    severity: str
    address: str
    tf_type: str
    expectation: str
    actual: Any
    remediation: str = ""
    well_architected: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ValidationResult:
    violations: list[Violation] = field(default_factory=list)
    unverified: list[dict[str, str]] = field(default_factory=list)  # values known only after apply

    @property
    def passed(self) -> bool:
        return not self.violations


def validate_resources(resources: dict[str, Resource], rules: list[Rule]) -> ValidationResult:
    result = ValidationResult()
    for rule in rules:
        for check in rule.checks:
            targets = [r for r in resources.values() if r.type == check.tf_type]
            for res in targets:
                if check.condition == "has_companion":
                    ok = any(c.type == check.companion and c.links_to(res, check.link) for c in resources.values())
                    actual = "present" if ok else None
                else:
                    ok, actual = evaluate(check, res.values, res.after_unknown)
                if ok is None:
                    result.unverified.append({"rule_id": rule.id, "address": res.address, "check": check.describe()})
                elif not ok:
                    result.violations.append(Violation(rule.id, rule.severity.value, res.address, res.type,
                                                       check.describe(), None if actual is UNKNOWN else actual,
                                                       rule.remediation, rule.well_architected))
    return result


def validate_plan(resources: dict[str, Resource], rules: list[Rule]) -> ValidationResult:
    return validate_resources(resources, rules)
