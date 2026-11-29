import unittest

from governance.reports import mcp_check_markdown


class McpCheckMarkdownTests(unittest.TestCase):
    def test_renders_tools_query_and_failures(self):
        servers = [
            {"name": "aws-knowledge", "transport": "http", "endpoint": "https://x", "ok": True, "error": "",
             "tools": [{"name": "aws___search_documentation", "description": "Search docs | fast",
                        "params": [("search_phrase", "string", True), ("limit", "integer", False)]}],
             "configured_tool": "search_documentation", "resolved_tool": "aws___search_documentation",
             "arguments": {"search_phrase": "q"}, "results": [
                 {"reference": "", "text": "1. REL10"}, {"reference": "https://docs.aws/x", "text": "# Page\n```code```"}]},
            {"name": "wa-security", "transport": "stdio", "endpoint": "uvx ...", "ok": False,
             "error": "ConnectError: refused", "tools": [], "configured_tool": "CheckSecurityServices",
             "resolved_tool": None, "arguments": {}, "results": []},
        ]
        md = mcp_check_markdown(servers, "rds", "reliability")
        self.assertIn("| aws-knowledge | http | yes | 1 |", md)
        self.assertIn("`search_phrase*`: string", md)
        self.assertIn("Search docs \\| fast", md)
        self.assertIn("#### 2. [https://docs.aws/x](https://docs.aws/x)", md)
        self.assertIn("````text", md)  # fence widened around embedded backticks
        self.assertIn("**Connection failed:** `ConnectError: refused`", md)


if __name__ == "__main__":
    unittest.main()
