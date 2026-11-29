import unittest

from governance.ingestion import parse_design, parse_markdown
from tests.helpers import EXAMPLES


class IngestionTests(unittest.TestCase):
    def setUp(self):
        self.meta = parse_design(EXAMPLES / "sample-design.md")

    def test_title(self):
        self.assertEqual(self.meta.title, "Order Processing Service")

    def test_resources(self):
        self.assertTrue({"rds", "s3", "lambda", "api_gateway", "sqs", "kms", "cloudwatch"} <= self.meta.resource_types())

    def test_data_flows(self):
        pairs = {(f.source, f.target) for f in self.meta.data_flows}
        self.assertIn(("Customer", "API Gateway"), pairs)
        self.assertIn(("API Gateway", "Lambda"), pairs)
        self.assertIn(("SQS", "Lambda"), pairs)
        first = next(f for f in self.meta.data_flows if f.source == "Customer")
        self.assertEqual(first.description, "order submission over HTTPS")

    def test_goals_and_parameters(self):
        self.assertIn("99.9% monthly availability", self.meta.goals)
        self.assertEqual(self.meta.parameters["region"], "eu-west-2")
        self.assertEqual(self.meta.parameters["environment"], "production")

    def test_plain_text_without_headings(self):
        meta = parse_markdown("A small app on EC2 behind a load balancer.")
        self.assertEqual(meta.resource_types(), {"ec2", "alb"})


if __name__ == "__main__":
    unittest.main()
