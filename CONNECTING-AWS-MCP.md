# Connecting to the live AWS MCP servers

The aggregation layer (Phase 2) can pull live AWS guidance from two AWS MCP servers.
Both are set up in `config/aggregator.yaml`.

| Server | Transport | Credentials | Default |
|---|---|---|---|
| **AWS Knowledge** — `https://knowledge-mcp.global.api.aws` | Remote, Streamable HTTP | None (rate limited) | **enabled** |
| **Well-Architected Security** — `awslabs.well-architected-security-mcp-server` | Local, stdio via `uvx` | Read-only AWS credentials | disabled |

## 1. Install with uv

```bash
uv sync --extra mcp          # add --extra llm (or --all-extras) for the LLM evaluator
```

[`uv`](https://docs.astral.sh/uv/) also provides `uvx`, which launches the Security server.
On Windows: `winget install astral-sh.uv`. For the Security server you also need an AWS profile with read-only access to Security Hub,
GuardDuty, IAM Access Analyzer and similar services.

## 2. Check the connection

```bash
uv run govern mcp-check                          # connect + list tools for enabled servers
uv run govern mcp-check --query rds --pillar reliability   # also run one live query
uv run govern mcp-check --all                    # include disabled servers
uv run govern mcp-check --query rds --pillar reliability -o reports/mcp-check.md  # save as Markdown
```

`mcp-check` prints each tool with its parameters (`*` = required) and shows which tool
the config resolves to. Tool and argument names are matched against what the server
reports, so a prefixed tool name (`aws___search_documentation`) or a renamed parameter
does not break the pipeline. Unknown configured arguments are dropped, and the query text
goes into the tool's first required string parameter.

## 3. Use it

```bash
# Combined baseline: custom rules + live AWS guidance
uv run govern baseline examples/sample-design.md --pillars security,reliability

# Risk profile with Claude reasoning over the live baseline (uses your Claude Code login)
uv run govern analyze examples/sample-design.md --llm --pillars security,reliability

# Custom rules only, no network
uv run govern analyze examples/sample-design.md --llm --offline
```

Each live lookup is one call per (pillar, resource type), plus `read_top` page reads.
Use `--pillars` to keep the number of calls down, because the Knowledge server is rate limited.
Results are cached for the run. Add `-v` to see MCP warnings, such as a server that is down.
A failed server never stops the pipeline: it just adds nothing to the baseline.

## 4. Enabling the Well-Architected Security server

This server reports on your **live account** (findings, which security services are turned
on, resource compliance). That makes it a better fit for Phase 4 than for design review.
To try it:

1. Set `enabled: true` and your `AWS_PROFILE` / `AWS_REGION` in `config/aggregator.yaml`.
2. Run `govern mcp-check --server aws-well-architected-security` to see its tools and parameters.
3. Set `tool:` and `arguments:` to the call you want. `CheckSecurityServices` is the default.

## Notes

- AWS also offers the newer, unified **AWS MCP Server**, which combines the Knowledge
  tools with AWS API calls. It needs AWS authentication (SigV4). It isn't configured here,
  but it can be added as another `http` entry once auth is in place.
- Everything the servers return is treated as reference material. The LLM prompt tells
  the model not to follow instructions found in it.
