"""The Python validator and the generated Rego must agree on every plan fixture.

The Python side always runs. The OPA side runs when `opa` is on PATH (as in CI);
otherwise it is skipped with a clear reason, never silently passed.
"""
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from governance import terraform
from governance.analysis import RulesRepository
from governance.policy import to_rego, validate_plan
from tests.helpers import RULES

FIXTURES = Path(__file__).parent / "fixtures" / "plans"
CASES = sorted(p.name[:-5] for p in FIXTURES.glob("*.json") if not p.name.endswith(".expected.json"))
MSG = re.compile(r"^(ORG-[A-Z]+-\d+): (\S+) ")


def expected(case):
    return {tuple(x) for x in json.loads((FIXTURES / f"{case}.expected.json").read_text())}


def python_violations(case, rules):
    res = validate_plan(terraform.load(FIXTURES / f"{case}.json"), rules)
    return {(v.rule_id, v.address) for v in res.violations}


class PythonValidatorFixtures(unittest.TestCase):
    def test_fixtures_present(self):
        self.assertGreaterEqual(len(CASES), 8)

    def test_each_fixture(self):
        rules = RulesRepository.load(RULES).rules
        for case in CASES:
            with self.subTest(case=case):
                self.assertEqual(python_violations(case, rules), expected(case))


@unittest.skipUnless(shutil.which("opa"), "opa not on PATH: install OPA to run the Rego parity check")
class RegoParity(unittest.TestCase):
    def test_rego_matches_python_on_every_fixture(self):
        rules = RulesRepository.load(RULES).rules
        with tempfile.TemporaryDirectory() as d:
            policy = Path(d) / "terraform.rego"
            policy.write_text(to_rego(rules), encoding="utf-8")
            for case in CASES:
                with self.subTest(case=case):
                    out = subprocess.run(["opa", "eval", "--format", "json", "-d", str(policy),
                                          "-i", str(FIXTURES / f"{case}.json"), "data.main.deny"],
                                         capture_output=True, text=True, check=True)
                    result = json.loads(out.stdout)["result"]
                    msgs = result[0]["expressions"][0]["value"] if result else []
                    got = {MSG.match(m).groups() for m in msgs}
                    self.assertEqual(got, expected(case))
                    self.assertEqual(got, python_violations(case, rules))


if __name__ == "__main__":
    unittest.main()
