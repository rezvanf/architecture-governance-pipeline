import json
import unittest

from governance import terraform
from governance.analysis import RulesRepository
from governance.audit import detect_drift
from governance.checks import Check, evaluate
from governance.policy import to_rego, validate_plan
from tests.helpers import EXAMPLES, RULES

TF = EXAMPLES / "terraform"


class TerraformLoaderTests(unittest.TestCase):
    def test_plan_loads_values_unknowns_and_references(self):
        res = terraform.load(TF / "plan.json")
        self.assertIn("aws_db_instance.orders", res)
        pab = res["aws_s3_bucket_public_access_block.invoices"]
        self.assertEqual(pab.after_unknown["bucket"], True)
        self.assertIn("aws_s3_bucket.invoices", pab.references["bucket"])
        self.assertTrue(pab.links_to(res["aws_s3_bucket.invoices"], "bucket"))

    def test_state_links_by_value(self):
        res = terraform.load(TF / "live-state.json")
        pab = res["aws_s3_bucket_public_access_block.invoices"]
        self.assertTrue(pab.links_to(res["aws_s3_bucket.invoices"], "bucket"))
        self.assertFalse(pab.links_to(res["aws_s3_bucket.scratch"], "bucket"))

    def test_deleted_and_data_resources_ignored(self):
        doc = {"planned_values": {"root_module": {"resources": [
            {"address": "aws_s3_bucket.a", "mode": "managed", "type": "aws_s3_bucket", "values": {}},
            {"address": "data.aws_caller_identity.me", "mode": "data", "type": "aws_caller_identity", "values": {}}],
            "child_modules": [{"resources": [
                {"address": "module.m.aws_s3_bucket.b", "mode": "managed", "type": "aws_s3_bucket", "values": {}}]}]}},
            "resource_changes": [{"address": "aws_s3_bucket.a", "change": {"actions": ["delete"]}}]}
        self.assertEqual(list(terraform.parse(doc)), ["module.m.aws_s3_bucket.b"])

    def test_unknown_values_are_not_failures(self):
        c = Check("aws_db_instance", "kms_key_id", "exists")
        self.assertEqual(evaluate(c, {}, {"kms_key_id": True})[0], None)
        self.assertEqual(evaluate(c, {}, {})[0], False)


class ValidationTests(unittest.TestCase):
    def setUp(self):
        self.rules = RulesRepository.load(RULES).rules

    def test_sample_plan(self):
        result = validate_plan(terraform.load(TF / "plan.json"), self.rules)
        self.assertEqual([(v.rule_id, v.address) for v in result.violations],
                         [("ORG-REL-001", "aws_db_instance.orders")])

    def test_bucket_without_companions_fails(self):
        doc = json.loads((TF / "plan.json").read_text())
        keep = {"aws_s3_bucket.invoices"}
        doc["planned_values"]["root_module"]["resources"] = [
            r for r in doc["planned_values"]["root_module"]["resources"] if r["address"] in keep]
        result = validate_plan(terraform.parse(doc), self.rules)
        ids = {v.rule_id for v in result.violations}
        self.assertEqual(ids, {"ORG-SEC-001", "ORG-SEC-002"})

    def test_generated_rego(self):
        rego = to_rego(self.rules)
        self.assertIn("package main", rego)
        self.assertIn('rc.type == "aws_db_instance"', rego)
        self.assertIn('object.get(rc.change.after, ["multi_az"], null) != true', rego)
        self.assertIn('object.get(rc.change.after, ["point_in_time_recovery", 0, "enabled"], null) != true', rego)
        self.assertIn('not has_companion(rc, "aws_s3_bucket_public_access_block", "bucket")', rego)
        self.assertNotIn("AWS::", rego)


class DriftTests(unittest.TestCase):
    def test_drift(self):
        rules = RulesRepository.load(RULES).rules
        report = detect_drift(terraform.load(TF / "plan.json"), terraform.load(TF / "live-state.json"), rules)
        changed = {(d.address, d.attribute) for d in report.config_drift if d.kind == "changed"}
        self.assertIn(("aws_s3_bucket_public_access_block.invoices", "block_public_acls"), changed)
        self.assertIn(("aws_db_instance.orders", "backup_retention_period"), changed)
        kinds = {(d.address, d.kind) for d in report.config_drift}
        self.assertIn(("aws_kms_key.data", "missing_resource"), kinds)
        self.assertIn(("aws_s3_bucket.scratch", "not_in_baseline"), kinds)
        violated = {(v.rule_id, v.address) for v in report.policy_violations}
        self.assertIn(("ORG-SEC-002", "aws_s3_bucket_public_access_block.invoices"), violated)
        self.assertIn(("ORG-SEC-002", "aws_s3_bucket.scratch"), violated)
        self.assertIn(("ORG-REL-002", "aws_db_instance.orders"), violated)
        self.assertIn(("ORG-COST-001", "aws_s3_bucket.scratch"), violated)
        self.assertFalse(report.clean)


if __name__ == "__main__":
    unittest.main()
