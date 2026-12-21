import unittest

from governance.analysis.intent import find_intent
from governance.ingestion import check_template, parse_design, parse_markdown
from tests.helpers import EXAMPLES, ROOT

TEMPLATE = ROOT / "templates" / "design-template.md"

FILLED = """# Payments Ledger

## Overview

- **Classification:** synthetic
- **Environment:** production
- **Region:** eu-west-2

## Components

- Amazon RDS for PostgreSQL: ledger store

## Data Flows

- Lambda -> RDS: write ledger entry

## Goals

- 99.9% monthly availability

## Reliability

RDS runs Multi-AZ with automated backups.
"""


def errors(meta):
    return [i.message for i in check_template(meta) if i.level == "error"]


class TemplateTests(unittest.TestCase):
    def test_template_layout_is_what_the_parser_reads(self):
        meta = parse_design(TEMPLATE)
        self.assertIn("classification", meta.parameters)
        self.assertIn("environment", meta.parameters)
        self.assertTrue(meta.goals)
        self.assertTrue(meta.data_flows)

    def test_unfilled_template_fails(self):
        errs = errors(parse_design(TEMPLATE))
        self.assertTrue(any("placeholder" in e for e in errs))

    def test_guidance_comments_are_not_design_content(self):
        meta = parse_design(TEMPLATE)
        # The guidance names many services and intent terms; none may leak through.
        self.assertEqual(meta.resource_types(), set())
        self.assertEqual(find_intent(meta.raw_text, ["multi-az", "encrypt", "backup"]).status, "missing")

    def test_filled_design_passes(self):
        self.assertEqual(errors(parse_markdown(FILLED)), [])

    def test_sample_design_passes(self):
        self.assertEqual(errors(parse_design(EXAMPLES / "sample-design.md")), [])

    def test_missing_classification_is_an_error(self):
        errs = errors(parse_markdown(FILLED.replace("- **Classification:** synthetic\n", "")))
        self.assertTrue(any("Classification" in e for e in errs))

    def test_no_services_is_an_error(self):
        meta = parse_markdown("# Idea\n\n## Overview\n\n- **Classification:** synthetic\n\nA new reporting tool.\n")
        self.assertTrue(any("no AWS services" in e for e in errors(meta)))

    def test_unknown_classification_is_a_warning(self):
        issues = check_template(parse_markdown(FILLED.replace("synthetic", "secret-ish")))
        self.assertTrue(any(i.level == "warning" and "secret-ish" in i.message for i in issues))


if __name__ == "__main__":
    unittest.main()
