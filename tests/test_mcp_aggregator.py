"""Offline tests for the live MCP aggregation layer (no network needed)."""
import contextlib
import types
import unittest

from governance.analysis import AggregationLayer, RulesRepository
from governance.analysis.aggregator import MCPServerConfig, MCPServerSource, ToolInfo, map_arguments, resolve_tool
from governance.models import Pillar

SEARCH_SCHEMA = {"type": "object", "required": ["search_phrase"],
                 "properties": {"search_phrase": {"type": "string"}, "limit": {"type": "integer"}}}
READ_SCHEMA = {"type": "object", "required": ["url"], "properties": {"url": {"type": "string"}}}


def _text(t):
    return types.SimpleNamespace(content=[types.SimpleNamespace(text=t)])


class FakeSession:
    def __init__(self):
        self.calls = []

    async def list_tools(self):
        return types.SimpleNamespace(tools=[
            types.SimpleNamespace(name="aws___search_documentation", description="", input_schema=SEARCH_SCHEMA),
            types.SimpleNamespace(name="aws___read_documentation", description="", inputSchema=READ_SCHEMA),
        ])

    async def call_tool(self, name, arguments=None):
        self.calls.append((name, arguments))
        if name.endswith("search_documentation"):
            return _text("1. Reliability pillar - https://docs.aws.amazon.com/wellarchitected/rel.html, more")
        return _text("# Reliability pillar\nUse multiple AZs.")


class FakeSource(MCPServerSource):
    def __init__(self, cfg):
        super().__init__(cfg)
        self.session = FakeSession()

    @contextlib.asynccontextmanager
    async def _session(self):
        yield self.session


def knowledge_cfg(**kw):
    base = dict(name="aws-knowledge", transport="http", url="https://example.invalid",
                tool="search_documentation", arguments={"search_phrase": "{query}", "limit": 5, "bogus": 1},
                read_tool="read_documentation", read_top=1)
    base.update(kw)
    return MCPServerConfig(**base)


class ToolMatchingTests(unittest.TestCase):
    def test_resolve_prefixed_name(self):
        tools = [ToolInfo("aws___search_documentation", "", SEARCH_SCHEMA), ToolInfo("aws___list_regions", "", {})]
        self.assertEqual(resolve_tool("search_documentation", tools).name, "aws___search_documentation")
        self.assertIsNone(resolve_tool("missing", tools))

    def test_map_arguments_drops_unknown_and_fills_query(self):
        tool = ToolInfo("search", "", SEARCH_SCHEMA)
        self.assertEqual(map_arguments({"q": "x", "limit": 3}, tool, "rds backups"),
                         {"limit": 3, "search_phrase": "rds backups"})

    def test_map_arguments_without_schema_keeps_all(self):
        self.assertEqual(map_arguments({"a": 1}, ToolInfo("t", "", {}), "q"), {"a": 1})


class LiveSourceFlowTests(unittest.TestCase):
    def test_query_searches_then_reads_top_result(self):
        src = FakeSource(knowledge_cfg())
        out = src.query(Pillar.RELIABILITY, "rds")
        calls = src.session.calls
        self.assertEqual(calls[0][0], "aws___search_documentation")
        self.assertEqual(calls[0][1], {"search_phrase": src._query_text(Pillar.RELIABILITY, "rds"), "limit": 5})
        self.assertEqual(calls[1], ("aws___read_documentation", {"url": "https://docs.aws.amazon.com/wellarchitected/rel.html"}))
        self.assertEqual(len(out), 2)
        self.assertEqual(out[1].reference, "https://docs.aws.amazon.com/wellarchitected/rel.html")

    def test_unknown_tool_returns_nothing(self):
        self.assertEqual(FakeSource(knowledge_cfg(tool="nope")).query(Pillar.SECURITY, "s3"), [])

    def test_connection_failure_is_swallowed(self):
        cfg = knowledge_cfg(url="http://127.0.0.1:9/mcp")
        self.assertEqual(MCPServerSource(cfg, timeout=10).query(Pillar.SECURITY, "s3"), [])

    def test_layer_merges_live_and_custom(self):
        layer = AggregationLayer([FakeSource(knowledge_cfg())])
        baseline = layer.baseline_for({"rds"}, [Pillar.RELIABILITY])
        self.assertEqual({g.source for g in baseline["reliability"]}, {"aws-knowledge"})
        layer.baseline_for({"rds"}, [Pillar.RELIABILITY])  # cached: no new calls
        self.assertEqual(len(layer.sources[0].session.calls), 2)


if __name__ == "__main__":
    unittest.main()
