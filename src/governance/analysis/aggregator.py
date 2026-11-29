"""MCP aggregation layer.

Acts as a proxy in front of several knowledge sources so the evaluator sees a
single, merged baseline:

* ``MCPServerSource`` — live queries to AWS MCP servers, configured in
  ``config/aggregator.yaml``. Two transports are supported:
    - ``http``  — remote Streamable HTTP servers, e.g. the AWS Knowledge MCP
      server at https://knowledge-mcp.global.api.aws (no AWS account needed);
    - ``stdio`` — local servers launched with ``uvx``, e.g. the
      Well-Architected Security MCP server (uses your AWS credentials).
* ``CustomRulesSource`` — the internal rules repository.

Every source returns ``Guidance`` items; the layer merges, de-duplicates and
caches them per (pillar, topic).

Tool names and argument names are discovered from the server at runtime
(``tools/list``), so small upstream changes — a renamed parameter, or a server
that prefixes its tool names (``aws___search_documentation``) — do not break
the pipeline. Run ``govern mcp-check`` to see what each server exposes.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, AsyncIterator, Protocol

import yaml

from ..models import Pillar
from .rules_repo import RulesRepository

log = logging.getLogger(__name__)

_URL = re.compile(r"https://[^\s\"'<>)\]]+")


@dataclass(frozen=True)
class Guidance:
    source: str
    pillar: str
    topic: str
    text: str
    reference: str = ""


class KnowledgeSource(Protocol):
    name: str

    def query(self, pillar: Pillar, topic: str) -> list[Guidance]: ...


class CustomRulesSource:
    name = "custom-rules"

    def __init__(self, repo: RulesRepository):
        self.repo = repo

    def query(self, pillar: Pillar, topic: str) -> list[Guidance]:
        out = []
        for r in self.repo.by_pillar(pillar):
            if topic in r.applies_to or "*" in r.applies_to:
                out.append(Guidance(self.name, pillar.value, topic,
                                    f"[{r.id}] {r.title}: {r.description}".strip(), ", ".join(r.references)))
        return out


# --------------------------------------------------------------------------- MCP


@dataclass
class MCPServerConfig:
    name: str
    transport: str = "stdio"              # "stdio" | "http"
    url: str = ""                         # http transport
    command: str = ""                     # stdio transport
    args: list[str] = field(default_factory=list)
    env: dict[str, str] = field(default_factory=dict)
    tool: str = ""                        # tool to call (exact name or suffix)
    arguments: dict[str, Any] = field(default_factory=dict)  # supports {pillar} / {topic} / {query}
    query: str = "AWS Well-Architected {pillar} pillar best practices for {topic}"
    read_tool: str = ""                   # optional: tool that fetches a page (e.g. read_documentation)
    read_top: int = 0                     # how many result URLs to fetch with read_tool
    max_chars: int = 4000
    enabled: bool = True


@dataclass
class ToolInfo:
    name: str
    description: str
    schema: dict[str, Any]

    @property
    def properties(self) -> dict[str, Any]:
        return (self.schema or {}).get("properties", {}) or {}

    @property
    def required(self) -> list[str]:
        return (self.schema or {}).get("required", []) or []


def resolve_tool(wanted: str, tools: list[ToolInfo]) -> ToolInfo | None:
    """Exact match first, then suffix match (handles prefixed names like ``aws___x``)."""
    if not wanted:
        return None
    for t in tools:
        if t.name == wanted:
            return t
    matches = [t for t in tools if t.name.endswith(wanted) or t.name.lower().endswith(wanted.lower())]
    return matches[0] if len(matches) == 1 else None


def map_arguments(configured: dict[str, Any], tool: ToolInfo, query_text: str) -> dict[str, Any]:
    """Fit configured arguments to the tool's real input schema.

    * Keeps configured arguments the schema knows about (all of them if the
      schema lists no properties).
    * If no string argument carries the query, puts ``query_text`` into the first
      required string property (or the first string property).
    """
    props = tool.properties
    args = dict(configured) if not props else {k: v for k, v in configured.items() if k in props}
    dropped = set(configured) - set(args)
    if dropped:
        log.info("%s: ignoring arguments not in schema: %s", tool.name, sorted(dropped))
    if props and not any(isinstance(args.get(k), str) and args[k] for k in props if props[k].get("type") == "string"):
        string_props = [k for k, v in props.items() if v.get("type") == "string"]
        target = next((k for k in tool.required if k in string_props), string_props[0] if string_props else None)
        if target:
            args[target] = query_text
    return args


def _text_of(result: Any) -> str:
    parts = []
    for c in getattr(result, "content", None) or []:
        t = getattr(c, "text", None)
        if t:
            parts.append(t)
    if not parts and getattr(result, "structuredContent", None):
        parts.append(json.dumps(result.structuredContent))
    if not parts and getattr(result, "structured_content", None):
        parts.append(json.dumps(result.structured_content))
    return "\n".join(parts)


class MCPServerSource:
    """Live MCP knowledge source. Requires the optional ``mcp`` package."""

    def __init__(self, cfg: MCPServerConfig, timeout: float = 60.0):
        self.cfg, self.name, self.timeout = cfg, cfg.name, timeout
        self._tools: list[ToolInfo] | None = None

    # -- transport ---------------------------------------------------------
    @contextlib.asynccontextmanager
    async def _session(self) -> AsyncIterator[Any]:
        from mcp import ClientSession  # optional dependency

        if self.cfg.transport == "http":
            try:  # mcp >= 2
                from mcp.client.streamable_http import streamable_http_client as http_client
            except ImportError:  # mcp 1.x
                from mcp.client.streamable_http import streamablehttp_client as http_client
            transport = http_client(self.cfg.url)
        elif self.cfg.transport == "stdio":
            from mcp import StdioServerParameters
            from mcp.client.stdio import stdio_client

            transport = stdio_client(StdioServerParameters(
                command=self.cfg.command, args=self.cfg.args, env=self.cfg.env or None))
        else:
            raise ValueError(f"{self.name}: unknown transport {self.cfg.transport!r}")

        async with transport as streams:
            read, write = streams[0], streams[1]
            async with ClientSession(read, write) as session:
                await session.initialize()
                yield session

    @staticmethod
    async def _list(session: Any) -> list[ToolInfo]:
        res = await session.list_tools()
        return [ToolInfo(t.name, getattr(t, "description", "") or "",
                         getattr(t, "input_schema", None) or getattr(t, "inputSchema", None) or {})
                for t in res.tools]

    def _run(self, coro: Any) -> Any:
        return asyncio.run(asyncio.wait_for(coro, self.timeout))

    # -- public API ----------------------------------------------------------
    def list_tools(self) -> list[ToolInfo]:
        async def go() -> list[ToolInfo]:
            async with self._session() as s:
                return await self._list(s)
        self._tools = self._run(go())
        return self._tools

    def _query_text(self, pillar: Pillar, topic: str) -> str:
        return self.cfg.query.format(pillar=pillar.value.replace("_", " "), topic=topic.replace("_", " "))

    def _render(self, pillar: Pillar, topic: str, query_text: str) -> dict[str, Any]:
        def fill(v: Any) -> Any:
            if isinstance(v, str):
                return v.format(pillar=pillar.value.replace("_", " "), topic=topic, query=query_text)
            return v
        return {k: fill(v) for k, v in self.cfg.arguments.items()}

    async def _query_async(self, pillar: Pillar, topic: str) -> list[Guidance]:
        query_text = self._query_text(pillar, topic)
        async with self._session() as s:
            tools = self._tools or await self._list(s)
            self._tools = tools
            tool = resolve_tool(self.cfg.tool, tools)
            if tool is None:
                log.warning("%s: tool %r not found; available: %s", self.name, self.cfg.tool,
                            ", ".join(t.name for t in tools))
                return []
            result = await s.call_tool(tool.name, map_arguments(self._render(pillar, topic, query_text), tool, query_text))
            text = _text_of(result)
            out = [Guidance(self.name, pillar.value, topic, text[: self.cfg.max_chars])] if text.strip() else []

            reader = resolve_tool(self.cfg.read_tool, tools)
            if reader and self.cfg.read_top > 0:
                seen: list[str] = []
                for url in _URL.findall(text):
                    url = url.rstrip(".,;")
                    if url not in seen:
                        seen.append(url)
                    if len(seen) >= self.cfg.read_top:
                        break
                url_prop = next((k for k in reader.properties if "url" in k.lower()), "url")
                for url in seen:
                    page = _text_of(await s.call_tool(reader.name, {url_prop: url}))
                    if page.strip():
                        out.append(Guidance(self.name, pillar.value, topic, page[: self.cfg.max_chars], url))
            return out

    def query(self, pillar: Pillar, topic: str) -> list[Guidance]:
        try:
            return self._run(self._query_async(pillar, topic))
        except ImportError:
            log.warning("mcp package not installed; skipping %s (pip install '.[mcp]')", self.name)
        except Exception as exc:  # network / server errors must not break the pipeline
            while getattr(exc, "exceptions", None):
                exc = exc.exceptions[0]
            log.warning("MCP source %s failed: %s: %s", self.name, type(exc).__name__, exc)
        return []


def load_server_configs(config_path: str | Path | None) -> tuple[list[MCPServerConfig], float]:
    if not config_path or not Path(config_path).exists():
        return [], 60.0
    cfg = yaml.safe_load(Path(config_path).read_text(encoding="utf-8")) or {}
    return [MCPServerConfig(**s) for s in cfg.get("mcp_servers", [])], float(cfg.get("timeout_seconds", 60))


# --------------------------------------------------------------------------- layer


class AggregationLayer:
    def __init__(self, sources: list[KnowledgeSource]):
        self.sources = sources
        self._cache: dict[tuple[str, str], list[Guidance]] = {}

    @classmethod
    def from_config(cls, config_path: str | Path | None, repo: RulesRepository,
                    live: bool = True) -> "AggregationLayer":
        sources: list[KnowledgeSource] = [CustomRulesSource(repo)]
        if live:
            servers, timeout = load_server_configs(config_path)
            sources += [MCPServerSource(s, timeout) for s in servers if s.enabled]
        return cls(sources)

    def baseline(self, pillar: Pillar, topic: str) -> list[Guidance]:
        key = (pillar.value, topic)
        if key not in self._cache:
            seen, merged = set(), []
            for src in self.sources:
                for g in src.query(pillar, topic):
                    if g.text not in seen:
                        seen.add(g.text)
                        merged.append(g)
            self._cache[key] = merged
        return self._cache[key]

    def baseline_for(self, resource_types: set[str], pillars: list[Pillar] | None = None) -> dict[str, list[Guidance]]:
        """Combined baseline for each pillar across the design's resources."""
        out: dict[str, list[Guidance]] = {}
        for pillar in pillars or list(Pillar):
            items = [g for t in sorted(resource_types) for g in self.baseline(pillar, t)]
            if items:
                out[pillar.value] = items
        return out

    def dump(self, resource_types: set[str], pillars: list[Pillar] | None = None) -> str:
        return json.dumps({p: [g.__dict__ for g in gs] for p, gs in self.baseline_for(resource_types, pillars).items()},
                          indent=2)
