"""Load Terraform JSON: plans (``terraform show -json plan.out``) and state
(``terraform show -json``) into one simple shape:

    {address: Resource(type, values, after_unknown, references, base, index)}

``references`` maps each argument to the resource addresses it refers to, taken
from a plan's ``configuration`` block (module-prefixed, so they compare with plan
addresses). State JSON has no configuration, so companion resources are matched
by value there instead (see ``links_to``).

Instances created with ``count`` / ``for_each`` share one configuration block.
A companion therefore matches a target when it references the target's *base*
address, and, if both are indexed, when their instance keys are the same
(``aws_s3_bucket_public_access_block.x["a"]`` <-> ``aws_s3_bucket.b["a"]``).
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

_INDEX = re.compile(r"\[[^\]]*\]")
_TRAILING_INDEX = re.compile(r"\[([^\]]*)\]$")


def base_address(address: str) -> str:
    """Address with every instance key removed: module.m[0].aws_s3_bucket.b["x"] -> module.m.aws_s3_bucket.b"""
    return _INDEX.sub("", address)


def instance_key(address: str) -> str | None:
    m = _TRAILING_INDEX.search(address)
    return m.group(1) if m else None


@dataclass
class Resource:
    address: str
    type: str
    values: dict[str, Any] = field(default_factory=dict)
    after_unknown: Any = None
    references: dict[str, list[str]] = field(default_factory=dict)

    @property
    def base(self) -> str:
        return base_address(self.address)

    @property
    def index(self) -> str | None:
        return instance_key(self.address)

    def links_to(self, other: "Resource", attribute: str) -> bool:
        """Does this resource's ``attribute`` point at ``other``?"""
        refs = [base_address(r) for r in self.references.get(attribute, [])]
        if any(r == other.base or r.startswith(other.base + ".") for r in refs):
            # Same config block reference; with count/for_each on both sides, pair by instance key.
            return self.index is None or other.index is None or self.index == other.index
        val = self.values.get(attribute)
        if val in (None, ""):
            return False
        ids = {other.values.get(k) for k in ("id", "bucket", "arn", "name")} - {None, ""}
        return val in ids


def _walk_module(module: dict[str, Any]) -> list[dict[str, Any]]:
    out = list(module.get("resources", []) or [])
    for child in module.get("child_modules", []) or []:
        out += _walk_module(child)
    return out


_NOT_RESOURCE = ("var.", "local.", "module.", "data.", "count.", "each.", "path.", "terraform.", "self.")


def _config_refs(module: dict[str, Any], prefix: str = "") -> dict[str, dict[str, list[str]]]:
    """base address -> {argument: [referenced resource addresses, with module prefix]}"""
    out: dict[str, dict[str, list[str]]] = {}
    for r in module.get("resources", []) or []:
        addr = prefix + r["address"]
        refs = {}
        for arg, expr in (r.get("expressions") or {}).items():
            if isinstance(expr, dict) and expr.get("references"):
                refs[arg] = [prefix + x for x in expr["references"] if not x.startswith(_NOT_RESOURCE)]
        out[addr] = refs
    for name, call in (module.get("module_calls") or {}).items():
        out.update(_config_refs(call.get("module", {}), f"{prefix}module.{name}."))
    return out


def load(path: str | Path) -> dict[str, Resource]:
    return parse(json.loads(Path(path).read_text(encoding="utf-8")))


def parse(doc: dict[str, Any]) -> dict[str, Resource]:
    """Accept a plan JSON or a state JSON; return managed resources by address."""
    if "planned_values" in doc:  # plan
        root = doc["planned_values"].get("root_module", {})
        changes = {rc["address"]: rc for rc in doc.get("resource_changes", []) or []}
        refs = _config_refs((doc.get("configuration") or {}).get("root_module", {}))
    else:  # state
        root = (doc.get("values") or {}).get("root_module", {})
        changes, refs = {}, {}

    out: dict[str, Resource] = {}
    for r in _walk_module(root):
        if r.get("mode", "managed") != "managed":
            continue
        addr = r["address"]
        rc = changes.get(addr, {})
        if rc and rc.get("change", {}).get("actions") == ["delete"]:
            continue
        out[addr] = Resource(addr, r["type"], r.get("values") or {},
                             rc.get("change", {}).get("after_unknown"),
                             refs.get(base_address(addr), {}))
    return out
