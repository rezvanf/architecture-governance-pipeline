import json
import tempfile
import unittest
from pathlib import Path

from governance import conformance as cp
from tests.helpers import ROOT

DOC_MD = """# Operational Best Practices for AWS Well-Architected Framework Security Pillar

| Control ID  | Control Description  | AWS Config Rule  | Guidance  |
| --- | --- | --- | --- |
| SEC-3 | How do you manage permissions for people and machines? Manage permissions to control access. | [s3-bucket-public-read-prohibited](https://docs.aws.amazon.com/config/latest/developerguide/s3-bucket-public-read-prohibited.html) | Manage access. |
| SEC-3 | How do you manage permissions for people and machines? Manage permissions to control access. | [rds-instance-public-access-check](https://docs.aws.amazon.com/config/latest/developerguide/rds-instance-public-access-check.html) | Manage access. |
| SEC-8 | How do you protect your data at rest? Protect your data at rest. | [s3-bucket-public-read-prohibited](https://docs.aws.amazon.com/x.html) | x |
"""
REL_MD = """| Control ID | Control Description | AWS Config Rule | Guidance |
| --- | --- | --- | --- |
| REL-10 | How do you use fault isolation to protect your workload? Fault isolated boundaries. | [rds-multi-az-support](https://docs.aws.amazon.com/r.html) | Multi-AZ. |
"""


def fake_fetch(url):
    if url.endswith("Security-Pillar.md"):
        return DOC_MD
    if url.endswith("Reliability-Pillar.md"):
        return REL_MD
    if url.endswith(".yaml") and "Data-Resiliency" not in url:
        return "Resources:\n  R:\n    Type: AWS::Config::ConfigRule\n"
    raise OSError("not found")


class ParseTests(unittest.TestCase):
    def test_parse_mapping(self):
        rules, controls = cp.parse_mapping_markdown(DOC_MD)
        self.assertEqual(rules["s3-bucket-public-read-prohibited"], ["SEC-3", "SEC-8"])
        self.assertEqual(rules["rds-instance-public-access-check"], ["SEC-3"])
        self.assertTrue(controls["SEC-8"].startswith("How do you protect your data at rest?"))

    def test_base_rule_name(self):
        self.assertEqual(cp.base_rule_name("rds-multi-az-support-conformance-pack-ab12cd34"), "rds-multi-az-support")


class SyncTests(unittest.TestCase):
    def test_sync_writes_templates_and_mapping_and_reports_errors(self):
        with tempfile.TemporaryDirectory() as d:
            status = cp.sync(ROOT / "config" / "conformance-packs.yaml", Path(d) / "t", Path(d) / "m.json", fetch=fake_fetch)
            self.assertIn("wa-security", status["templates"])
            self.assertTrue((Path(d) / "t" / "wa-reliability.yaml").exists())
            self.assertTrue(any("data-resiliency" in e for e in status["errors"]))  # template fetch failed
            self.assertTrue(any("ncsc-caf: mapping" in e for e in status["errors"]))  # docs page failed
            mapping = json.loads((Path(d) / "m.json").read_text())
            wa = mapping["frameworks"]["well-architected"]
            self.assertEqual(wa["rules"]["rds-multi-az-support"], ["REL-10"])
            self.assertEqual(len(wa["sources"]), 2)


class FakeConfig:
    def describe_conformance_packs(self, **kw):
        return {"ConformancePackDetails": [{"ConformancePackName": "governance-wa-reliability"}]}

    def get_conformance_pack_compliance_details(self, ConformancePackName, NextToken=None):
        def res(rule, rid, comp):
            return {"ComplianceType": comp, "EvaluationResultIdentifier": {"EvaluationResultQualifier": {
                "ConfigRuleName": rule, "ResourceType": "AWS::RDS::DBInstance", "ResourceId": rid}}}
        if NextToken is None:
            return {"ConformancePackRuleEvaluationResults": [res("rds-multi-az-support-conformance-pack-x1", "db-1", "NON_COMPLIANT")],
                    "NextToken": "p2"}
        return {"ConformancePackRuleEvaluationResults": [res("rds-multi-az-support-conformance-pack-x1", "db-2", "COMPLIANT"),
                                                         res("mystery-rule-conformance-pack-x1", "db-1", "NON_COMPLIANT")]}

    def describe_config_rules(self, ConfigRuleNames):
        return {"ConfigRules": [{"ConfigRuleName": n, "Source": {"SourceIdentifier": "RDS_MULTI_AZ_SUPPORT" if "rds" in n else "X"}}
                                for n in ConfigRuleNames]}


class CollectAndReportTests(unittest.TestCase):
    def test_collect_paginates_and_report_groups_by_wa_id(self):
        snap = cp.collect(FakeConfig())
        rules = {r["rule"]: r for r in snap["packs"][0]["rules"]}
        self.assertEqual(len(rules["rds-multi-az-support-conformance-pack-x1"]["results"]), 2)
        mapping = {"frameworks": {"well-architected": {"rules": {"rds-multi-az-support": ["REL-10"]},
                                                       "controls": {"REL-10": "How do you use fault isolation? x"}}}}
        report = cp.build_report(snap, mapping)
        self.assertEqual(report["packs"][0]["rules_non_compliant"], 2)
        self.assertEqual(report["controls"][0]["control"], "REL-10")
        self.assertEqual(report["controls"][0]["non_compliant_resources"], ["AWS::RDS::DBInstance:db-1"])
        self.assertEqual(report["unmapped_failing_rules"], ["mystery-rule"])
        md = cp.report_markdown(report)
        self.assertIn("| **REL-10** | How do you use fault isolation? | `rds-multi-az-support` | 1 |", md)
        self.assertIn("- `mystery-rule`", md)

    def test_source_identifier_fallback(self):
        mapping = {"frameworks": {"well-architected": {"rules": {"rds-multi-az-support": ["REL-10"]}}}}
        self.assertEqual(cp.controls_for("custom-name", "RDS_MULTI_AZ_SUPPORT", mapping, "well-architected"), ["REL-10"])


if __name__ == "__main__":
    unittest.main()


class SyncFailureTests(unittest.TestCase):
    def test_failed_sync_keeps_existing_mapping(self):
        with tempfile.TemporaryDirectory() as d:
            m = Path(d) / "m.json"
            m.write_text('{"frameworks": {"well-architected": {"rules": {"x": ["SEC-1"]}}}}')
            def down(url):
                raise OSError("offline")
            status = cp.sync(ROOT / "config" / "conformance-packs.yaml", Path(d) / "t", m, fetch=down)
            self.assertFalse(status["mapping_written"])
            self.assertIn('"SEC-1"', m.read_text())
