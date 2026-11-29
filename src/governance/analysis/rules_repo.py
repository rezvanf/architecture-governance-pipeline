"""Internal custom rules repository (organization-specific standards)."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from ..checks import Check
from ..models import Pillar, Severity


@dataclass
class Rule:
    id: str
    title: str
    pillar: Pillar
    severity: Severity
    applies_to: list[str]
    description: str = ""
    remediation: str = ""
    requires_any: list[str] = field(default_factory=list)   # design-intent terms
    checks: list[Check] = field(default_factory=list)       # IaC / runtime checks
    references: list[str] = field(default_factory=list)
    well_architected: list[str] = field(default_factory=list)  # e.g. ["REL-10"] (pillar-question IDs)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Rule":
        missing = {"id", "title", "pillar", "severity"} - d.keys()
        if missing:
            raise ValueError(f"Rule {d.get('id', '?')} missing fields: {sorted(missing)}")
        return cls(
            id=d["id"],
            title=d["title"],
            pillar=Pillar(d["pillar"]),
            severity=Severity(d["severity"]),
            applies_to=[a.lower() for a in d.get("applies_to", [])],
            description=d.get("description", ""),
            remediation=d.get("remediation", ""),
            requires_any=[t.lower() for t in d.get("intent", {}).get("requires_any", [])],
            checks=[Check.from_dict(c) for c in d.get("checks", [])],
            references=d.get("references", []),
            well_architected=[str(w).upper() for w in d.get("well_architected", [])],
        )


class RulesRepository:
    def __init__(self, rules: list[Rule] | None = None):
        self.rules = rules or []

    @classmethod
    def load(cls, directory: str | Path) -> "RulesRepository":
        rules: list[Rule] = []
        for f in sorted(Path(directory).rglob("*.y*ml")):
            data = yaml.safe_load(f.read_text(encoding="utf-8"))
            for item in data if isinstance(data, list) else [data]:
                rules.append(Rule.from_dict(item))
        ids = [r.id for r in rules]
        dupes = {i for i in ids if ids.count(i) > 1}
        if dupes:
            raise ValueError(f"Duplicate rule ids: {sorted(dupes)}")
        return cls(rules)

    def for_resources(self, resource_types: set[str]) -> list[Rule]:
        return [r for r in self.rules if "*" in r.applies_to or resource_types & set(r.applies_to)]

    def by_pillar(self, pillar: Pillar) -> list[Rule]:
        return [r for r in self.rules if r.pillar == pillar]
