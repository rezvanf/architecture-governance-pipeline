"""Shared data models passed between pipeline phases."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class Pillar(str, Enum):
    SECURITY = "security"
    RELIABILITY = "reliability"
    PERFORMANCE = "performance"
    OPERATIONAL_EXCELLENCE = "operational_excellence"
    COST_OPTIMIZATION = "cost_optimization"
    SUSTAINABILITY = "sustainability"


class Severity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"

    @property
    def weight(self) -> int:
        return {"low": 1, "medium": 3, "high": 7, "critical": 10}[self.value]


@dataclass
class Resource:
    """A resource type mentioned in the design (e.g. 's3', 'rds')."""
    type: str
    mentions: list[str] = field(default_factory=list)  # sentences where it appears


@dataclass
class DataFlow:
    source: str
    target: str
    description: str = ""


@dataclass
class DesignMetadata:
    """Phase 1 output: standardized representation of design intent."""
    title: str
    source_file: str
    sections: dict[str, str] = field(default_factory=dict)
    resources: list[Resource] = field(default_factory=list)
    data_flows: list[DataFlow] = field(default_factory=list)
    goals: list[str] = field(default_factory=list)
    parameters: dict[str, str] = field(default_factory=dict)
    raw_text: str = ""

    def resource_types(self) -> set[str]:
        return {r.type for r in self.resources}

    def to_dict(self, include_raw: bool = False) -> dict[str, Any]:
        d = asdict(self)
        if not include_raw:
            d.pop("raw_text", None)
        return d


@dataclass
class Finding:
    rule_id: str
    title: str
    pillar: Pillar
    severity: Severity
    message: str
    resource: str | None = None
    remediation: str = ""
    source: str = "rules"  # "rules" | "llm" | "aws-well-architected"
    well_architected: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["pillar"] = self.pillar.value
        d["severity"] = self.severity.value
        return d


@dataclass
class RiskProfile:
    """Phase 2 output."""
    design_title: str
    findings: list[Finding] = field(default_factory=list)
    addressed: list[dict[str, str]] = field(default_factory=list)  # rules the design satisfies, with evidence

    def score_by_pillar(self) -> dict[str, int]:
        scores = {p.value: 0 for p in Pillar}
        for f in self.findings:
            scores[f.pillar.value] += f.severity.weight
        return scores

    @property
    def total_score(self) -> int:
        return sum(self.score_by_pillar().values())

    @property
    def passed(self) -> bool:
        return not any(f.severity in (Severity.HIGH, Severity.CRITICAL) for f in self.findings)

    def to_dict(self) -> dict[str, Any]:
        return {
            "design_title": self.design_title,
            "passed": self.passed,
            "total_risk_score": self.total_score,
            "risk_by_pillar": self.score_by_pillar(),
            "findings": [f.to_dict() for f in self.findings],
            "addressed": self.addressed,
        }
