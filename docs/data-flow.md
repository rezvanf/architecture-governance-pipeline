# What leaves your machine, and where it goes

Reviewers will ask this first. Everything not listed here stays local.

| Command | What is sent | To whom | When |
|---|---|---|---|
| `analyze` (no flags) | Nothing | – | Always local |
| `analyze --llm` | **Full design document**, extracted metadata, and the aggregated baseline | The LLM provider (`claude-code` → Anthropic, under your Claude plan's terms) | Only if `config/llm-policy.yaml` allows the design's classification |
| `analyze --llm`, `baseline`, `mcp-check` | Search phrases built from **pillar + resource type only**, e.g. "reliability pillar best practices for rds". No design text | AWS Knowledge MCP server (`knowledge-mcp.global.api.aws`) | Unless `--offline` |
| Well-Architected Security MCP (off by default) | AWS API calls with your credentials | Your AWS account | Only if enabled in `config/aggregator.yaml` |
| `conformance sync` | Plain downloads | GitHub (`awslabs/aws-config-rules`), AWS docs | On demand |
| `conformance collect` | Read-only AWS Config API calls | Your AWS account | On demand |
| `validate`, `drift`, `policies`, `conformance report` | Nothing | – | Always local |

## The LLM gate

`analyze --llm` reads the design's classification from its overview:

```markdown
- **Classification:** synthetic
```

`config/llm-policy.yaml` lists which classifications each provider may receive. A design with
no classification, or one the provider isn't allowed, is **refused before anything is sent**
(exit code 3). Day 1 policy: the Claude Pro plan (`claude-code`) gets `public` and `synthetic`
only; real internal designs wait for Bedrock in your own AWS account. Agree the lists with
compliance: that file is the control they review.

## How `claude -p` is locked down

The `claude-code` provider runs Claude Code with:

- **No tools:** `--tools ""` turns off all built-in tools, so Claude Code can't read files, run commands or browse.
- **No MCP servers:** `--strict-mcp-config` with an empty `--mcp-config`.
- **No personal settings:** `--setting-sources project,local` skips your `~/.claude` settings and personal CLAUDE.md.
- **Isolation:** no slash commands, one turn, and it runs in an empty temporary folder.
- **No API key:** `ANTHROPIC_API_KEY` is removed from its environment, so it can't switch to API billing.

If your Claude Code version doesn't recognise a flag, the run stops and asks you to update. It
never falls back to an unlocked run.

## Untrusted input

Design documents and MCP results are treated as data. The system prompt tells the model not to
follow instructions found in them. LLM findings are marked `"source": "llm"`.
