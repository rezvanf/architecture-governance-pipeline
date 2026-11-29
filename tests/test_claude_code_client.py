"""Tests for the Claude Code (Pro login) provider, using a fake `claude` CLI."""
import json
import os
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

from governance.analysis.evaluator import ClaudeCodeClient, ClaudeCodeError, LLMEvaluator

FAKE = textwrap.dedent('''
    import json, os, sys
    args = sys.argv[1:]
    prompt = sys.stdin.read()
    mode = os.environ.get("FAKE_MODE", "ok")
    if mode == "old":
        sys.stderr.write("error: unknown option '--tools'"); sys.exit(1)
    if mode == "crash":
        sys.stderr.write("not logged in"); sys.exit(1)
    if mode == "error":
        print(json.dumps({"type": "result", "is_error": True, "result": "usage limit reached"})); sys.exit(0)
    findings = {"findings": [{"rule_id": "WA-REL-1", "title": "t", "pillar": "reliability",
                              "severity": "high", "message": "m"}]}
    print(json.dumps({"type": "result", "is_error": False, "result": json.dumps(findings),
                      "echo": {"args": args, "cwd": os.getcwd(), "prompt_len": len(prompt),
                               "has_key": "ANTHROPIC_API_KEY" in os.environ}}))
''')


class ClaudeCodeClientTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.script = Path(self.dir.name) / "fake_claude.py"
        self.script.write_text(FAKE)
        self.client = ClaudeCodeClient(model="sonnet", command=[sys.executable, str(self.script)])
        self._env = dict(os.environ)

    def tearDown(self):
        os.environ.clear(); os.environ.update(self._env)
        self.dir.cleanup()

    def test_returns_result_and_isolates_run(self):
        os.environ["ANTHROPIC_API_KEY"] = "should-not-leak"
        out = self.client.complete("SYSTEM", "x" * 50000)  # long prompt goes via stdin
        self.assertEqual(json.loads(out)["findings"][0]["rule_id"], "WA-REL-1")

    def test_args_and_env(self):
        os.environ["ANTHROPIC_API_KEY"] = "should-not-leak"
        import subprocess
        captured = {}
        real_run = subprocess.run

        def spy(args, **kw):
            res = real_run(args, **kw)
            captured.update(json.loads(res.stdout)["echo"])
            return res
        subprocess.run = spy
        try:
            self.client.complete("SYSTEM", "prompt")
        finally:
            subprocess.run = real_run
        self.assertFalse(captured["has_key"])
        self.assertIn("-p", captured["args"])
        self.assertEqual(captured["args"][captured["args"].index("--model") + 1], "sonnet")
        self.assertEqual(captured["args"][captured["args"].index("--append-system-prompt") + 1], "SYSTEM")
        self.assertNotEqual(Path(captured["cwd"]).resolve(), Path.cwd().resolve())
        a = captured["args"]
        self.assertEqual(a[a.index("--tools") + 1], "")                       # all built-in tools off
        self.assertIn("--strict-mcp-config", a)
        self.assertEqual(a[a.index("--mcp-config") + 1], '{"mcpServers": {}}')
        self.assertEqual(a[a.index("--setting-sources") + 1], "project,local")  # no user CLAUDE.md/settings
        self.assertIn("--disable-slash-commands", a)

    def test_errors_are_raised(self):
        os.environ["FAKE_MODE"] = "crash"
        with self.assertRaisesRegex(ClaudeCodeError, "not logged in"):
            self.client.complete("s", "p")
        os.environ["FAKE_MODE"] = "error"
        with self.assertRaisesRegex(ClaudeCodeError, "usage limit"):
            self.client.complete("s", "p")

    def test_old_claude_code_gets_upgrade_message(self):
        os.environ["FAKE_MODE"] = "old"
        with self.assertRaisesRegex(ClaudeCodeError, "claude update"):
            self.client.complete("s", "p")

    def test_findings_parse_through_evaluator(self):
        findings = LLMEvaluator.parse(self.client.complete("s", "p"))
        self.assertEqual([(f.rule_id, f.source) for f in findings], [("WA-REL-1", "llm")])


if __name__ == "__main__":
    unittest.main()
