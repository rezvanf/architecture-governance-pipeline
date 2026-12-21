"""Checks that a parsed design follows templates/design-template.md.

The parser is heuristic: a design written in its own layout parses without
error but can lose its classification, goals or services without warning.
These checks make that visible. ``govern ingest --strict`` fails on errors.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from ..llm_policy import design_classification
from ..models import DesignMetadata
from .catalog import CLASSIFICATIONS
from .parser import strip_comments

_H1 = re.compile(r"^#\s+\S", re.M)
_PLACEHOLDER = re.compile(r"<(?:->|[^<>\n]){1,80}>")


@dataclass
class TemplateIssue:
    level: str  # "error" | "warning"
    message: str

    def __str__(self) -> str:
        return f"{self.level}: {self.message}"


def check_template(design: DesignMetadata) -> list[TemplateIssue]:
    issues: list[TemplateIssue] = []
    err = lambda m: issues.append(TemplateIssue("error", m))
    warn = lambda m: issues.append(TemplateIssue("warning", m))
    text = strip_comments(design.raw_text)

    if not _H1.search(text):
        err("no '# Title' heading; the title was guessed from the first line.")

    raw_cls = design.parameters.get("classification") or design.parameters.get("data classification")
    if not raw_cls:
        err("no '- **Classification:** <level>' line under '## Overview'; "
            "the design counts as unclassified and analyze --llm will refuse it.")
    elif raw_cls.startswith("<"):
        err("Classification is still the template placeholder.")
    elif design_classification(design) not in CLASSIFICATIONS:
        warn(f"Classification '{raw_cls}' is not one of: {', '.join(CLASSIFICATIONS)}.")

    if "environment" not in design.parameters:
        warn("no '- **Environment:**' line under '## Overview'.")
    if not design.resources:
        err("no AWS services recognised; list them by name under '## Components' "
            "(rules are chosen by service, so none would be checked).")
    if not design.data_flows:
        warn("no data flows found; write them as 'Source -> Target: what moves' under '## Data Flows'.")
    if not design.goals:
        warn("no goals found; add bullets under '## Goals'.")

    left = sorted(set(_PLACEHOLDER.findall(text)))
    if left:
        shown = ", ".join(left[:5]) + (" ..." if len(left) > 5 else "")
        err(f"{len(left)} template placeholder(s) not filled in: {shown}")
    return issues
