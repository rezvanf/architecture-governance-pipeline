"""Attribute-check engine shared by Phase 3 (Terraform plan) and Phase 4 (Terraform state).

A check asserts something about every Terraform resource of one type, e.g.
``aws_db_instance.multi_az == true``. Attribute paths are dotted, with list
indices for nested blocks, as Terraform's JSON shows them:
``server_side_encryption.0.enabled``.

``has_companion`` covers the AWS provider's split resources: an ``aws_s3_bucket``
is only private when an ``aws_s3_bucket_public_access_block`` points at it.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

MISSING = object()
UNKNOWN = object()  # value is only known after apply

CONDITIONS = ("exists", "equals", "not_equals", "in", "gte", "lte", "has_companion")


@dataclass
class Check:
    tf_type: str
    attribute: str = ""                 # dotted path inside the resource's values
    condition: str = "exists"
    value: Any = None
    companion: str = ""                 # has_companion: the companion resource type
    link: str = "bucket"                # has_companion: companion attribute that references this resource

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Check":
        cond = d.get("condition", "exists")
        if cond not in CONDITIONS:
            raise ValueError(f"Unknown condition {cond!r} (expected one of {', '.join(CONDITIONS)})")
        if cond == "has_companion" and not d.get("companion"):
            raise ValueError("has_companion needs 'companion'")
        if cond != "has_companion" and not d.get("attribute"):
            raise ValueError(f"{d.get('tf_type')}: condition {cond} needs 'attribute'")
        return cls(d["tf_type"], d.get("attribute", ""), cond, d.get("value"),
                   d.get("companion", ""), d.get("link", "bucket"))

    def describe(self) -> str:
        if self.condition == "has_companion":
            return f"{self.tf_type} must have a {self.companion} (via {self.link})"
        if self.condition == "exists":
            return f"{self.tf_type}.{self.attribute} must be set"
        return f"{self.tf_type}.{self.attribute} {self.condition} {json.dumps(self.value)}"


def get_path(obj: Any, path: str) -> Any:
    cur = obj
    for part in path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        elif isinstance(cur, list) and part.isdigit() and int(part) < len(cur):
            cur = cur[int(part)]
        else:
            return MISSING
    return MISSING if cur is None else cur


def is_unknown(after_unknown: Any, path: str) -> bool:
    """True if Terraform marks the attribute (or a parent block) as known only after apply."""
    cur = after_unknown
    for part in path.split("."):
        if cur is True:
            return True
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        elif isinstance(cur, list) and part.isdigit() and int(part) < len(cur):
            cur = cur[int(part)]
        else:
            return False
    return cur is True


def evaluate(check: Check, values: dict[str, Any], after_unknown: Any = None) -> tuple[bool | None, Any]:
    """Return (passed, actual). passed is None when the value is unknown until apply."""
    if after_unknown and is_unknown(after_unknown, check.attribute):
        return None, UNKNOWN
    actual = get_path(values or {}, check.attribute)
    if actual is MISSING or actual in ({}, []):
        return (False, None)
    v = check.value
    cond = check.condition
    if cond == "exists":
        return True, actual
    if cond == "equals":
        return actual == v, actual
    if cond == "not_equals":
        return actual != v, actual
    if cond == "in":
        return actual in (v or []), actual
    try:
        if cond == "gte":
            return float(actual) >= float(v), actual
        if cond == "lte":
            return float(actual) <= float(v), actual
    except (TypeError, ValueError):
        return False, actual
    raise ValueError(f"Unsupported condition here: {cond}")
