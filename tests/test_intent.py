import unittest

from governance.analysis import RulesRepository, analyze
from governance.analysis.intent import find_intent
from governance.ingestion import parse_markdown
from tests.helpers import RULES


class IntentMatchingTests(unittest.TestCase):
    def test_word_start_not_substring(self):
        self.assertEqual(find_intent("We assess classes of data.", ["sse"]).status, "missing")
        self.assertEqual(find_intent("Backstage portal for developers.", ["tag"]).status, "missing")
        self.assertEqual(find_intent("Buckets use SSE-KMS.", ["sse"]).status, "addressed")
        self.assertEqual(find_intent("All resources are tagged.", ["tag"]).status, "addressed")

    def test_derived_forms(self):
        m = find_intent("Data is encrypted at rest with KMS.", ["encrypt"])
        self.assertEqual((m.status, m.term), ("addressed", "encrypt"))
        self.assertEqual(find_intent("Encryption everywhere.", ["encrypt"]).status, "addressed")

    def test_negation_before_and_after(self):
        self.assertEqual(find_intent("Encryption is not required for this service.", ["encrypt"]).status, "negated")
        self.assertEqual(find_intent("There are no backups.", ["backup"]).status, "negated")
        self.assertEqual(find_intent("Runs without Multi-AZ.", ["multi-az"]).status, "negated")
        # a negation in another clause doesn't count
        self.assertEqual(find_intent("We use KMS, not plaintext.", ["kms"]).status, "addressed")
        self.assertEqual(find_intent("Not cheap, but encrypted with KMS.", ["encrypt"]).status, "addressed")

    def test_positive_sentence_wins_over_negated_one(self):
        text = "Backups are not optional. Daily backups are kept for 35 days."
        self.assertEqual(find_intent(text, ["backup"]).status, "addressed")

    def test_multi_word_terms(self):
        self.assertEqual(find_intent("We block public access on every bucket.", ["block public access"]).status, "addressed")
        self.assertEqual(find_intent("Multi AZ standby.", ["multi az"]).status, "addressed")


class EvaluatorUsesIntentTests(unittest.TestCase):
    def test_review_reproduction_now_caught(self):
        text = ("# X\nOrders in RDS. We assess classes of data. Encryption is not required. "
                "Single AZ only. Backstage monitoring via CloudWatch.")
        p = analyze(parse_markdown(text), RulesRepository.load(RULES))
        ids = {f.rule_id for f in p.findings}
        self.assertTrue({"ORG-SEC-001", "ORG-REL-001", "ORG-REL-002", "ORG-COST-001"} <= ids)
        sec = next(f for f in p.findings if f.rule_id == "ORG-SEC-001")
        self.assertIn("Encryption is not required", sec.message)
        self.assertIn("ORG-OPS-001", {a["rule_id"] for a in p.addressed})

    def test_evidence_recorded(self):
        p = analyze(parse_markdown("# Y\nRDS Postgres, Multi-AZ, KMS encrypted."), RulesRepository.load(RULES))
        ev = {a["rule_id"]: a["evidence"] for a in p.addressed}
        self.assertIn("Multi-AZ", ev["ORG-REL-001"])


if __name__ == "__main__":
    unittest.main()
