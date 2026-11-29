import tempfile
import unittest
from pathlib import Path

from governance import cli, llm_policy
from governance.ingestion import parse_design, parse_markdown
from tests.helpers import EXAMPLES, ROOT

POLICY = ROOT / "config" / "llm-policy.yaml"


class PolicyTests(unittest.TestCase):
    def test_sample_design_is_synthetic_and_allowed(self):
        d = llm_policy.check(parse_design(EXAMPLES / "sample-design.md"), "claude-code", POLICY)
        self.assertTrue(d.allowed, d.reason)
        self.assertEqual(d.classification, "synthetic")

    def test_unclassified_refused_with_hint(self):
        d = llm_policy.check(parse_markdown("# Svc\n## Overview\n- **Owner:** me\n"), "claude-code", POLICY)
        self.assertFalse(d.allowed)
        self.assertEqual(d.classification, "unclassified")
        self.assertIn("Classification:", d.reason)

    def test_confidential_refused_for_pro_plan(self):
        d = llm_policy.check(parse_markdown("# Svc\n## Overview\n- **Classification:** Confidential\n"), "claude-code", POLICY)
        self.assertFalse(d.allowed)
        self.assertEqual(d.classification, "confidential")

    def test_unknown_provider_and_missing_policy_refuse(self):
        design = parse_design(EXAMPLES / "sample-design.md")
        self.assertFalse(llm_policy.check(design, "bedrock", POLICY).allowed)
        self.assertFalse(llm_policy.check(design, "claude-code", "/nope/policy.yaml").allowed)

    def test_cli_refuses_before_contacting_anything(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "design.md"
            f.write_text("# Internal svc\n## Overview\n- **Classification:** internal\n\nRDS database.\n")
            self.assertEqual(cli.main(["analyze", str(f), "--llm", "--offline"]), 3)


if __name__ == "__main__":
    unittest.main()
