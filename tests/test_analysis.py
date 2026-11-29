import unittest

from governance.analysis import AggregationLayer, LLMEvaluator, RulesRepository, analyze
from governance.ingestion import parse_design, parse_markdown
from governance.models import Severity
from tests.helpers import EXAMPLES, RULES


class FakeLLM:
    def __init__(self, response):
        self.response, self.prompts = response, []

    def complete(self, system, prompt):
        self.prompts.append(prompt)
        return self.response


class AnalysisTests(unittest.TestCase):
    def setUp(self):
        self.repo = RulesRepository.load(RULES)

    def test_rules_load(self):
        self.assertGreaterEqual(len(self.repo.rules), 6)

    def test_sample_design_findings(self):
        profile = analyze(parse_design(EXAMPLES / "sample-design.md"), self.repo)
        ids = {f.rule_id for f in profile.findings}
        self.assertIn("ORG-SEC-002", ids)      # public access not addressed
        self.assertIn("ORG-REL-001", ids)      # multi-AZ not addressed
        self.assertNotIn("ORG-SEC-001", ids)   # encryption is addressed
        self.assertNotIn("ORG-OPS-001", ids)   # CloudWatch is addressed
        self.assertFalse(profile.passed)
        self.assertEqual(profile.findings[0].severity, Severity.CRITICAL)

    def test_compliant_design_passes(self):
        text = ("# Svc\nRDS Postgres, Multi-AZ, KMS encrypted, daily backup. "
                "CloudWatch alarms. All resources tagged with cost centre.")
        self.assertTrue(analyze(parse_markdown(text), self.repo).passed)

    def test_aggregator_merges_custom_rules(self):
        agg = AggregationLayer.from_config(None, self.repo)
        baseline = agg.baseline_for({"rds"})
        self.assertIn("security", baseline)
        self.assertIn("reliability", baseline)

    def test_llm_findings_merged(self):
        response = '{"findings": [{"rule_id": "WA-PERF-1", "title": "No caching", "pillar": "performance", ' \
                   '"severity": "medium", "message": "Add caching"}, {"pillar": "bogus", "severity": "high"}]}'
        llm = FakeLLM(response)
        evaluator = LLMEvaluator(llm, AggregationLayer.from_config(None, self.repo))
        profile = analyze(parse_design(EXAMPLES / "sample-design.md"), self.repo, evaluator)
        llm_findings = [f for f in profile.findings if f.source == "llm"]
        self.assertEqual([f.rule_id for f in llm_findings], ["WA-PERF-1"])
        self.assertIn("Combined baseline", llm.prompts[0])


if __name__ == "__main__":
    unittest.main()
