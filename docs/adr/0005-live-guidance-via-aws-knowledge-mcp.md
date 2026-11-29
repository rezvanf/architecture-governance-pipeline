# ADR-0005: Live Well-Architected guidance via AWS Knowledge MCP

- **Status:** Accepted
- **Date:** 2026-11-29
- **Deciders:** Ferdi
- **Phase(s):** 2

## Context

The proposal rejects static, fine-tuned knowledge bases: Well-Architected guidance changes
and stale advice is a governance risk. AWS runs a managed, remote AWS Knowledge MCP server
that needs no AWS account and is rate limited. A separate Well-Architected Security MCP server
inspects a live account, using credentials.

## Decision

- An aggregation layer merges custom rules with live results from MCP servers configured
  in `config/aggregator.yaml`.
- The **AWS Knowledge MCP** (Streamable HTTP) is on by default. Queries contain only
  pillar + resource type, never design text (`docs/data-flow.md`).
- Tool and argument names are discovered at runtime (`tools/list`) to survive upstream renames.
  `govern mcp-check` verifies connectivity.
- MCP failures **degrade, never fail**: analysis continues on custom rules.
- The Well-Architected Security MCP server is configured but off. It suits Phase 4.

## Consequences

- **Positive:** current guidance with no knowledge base to maintain; no credentials needed.
- **Negative:** network dependency; one call per (pillar × resource type) against a rate-limited service.
- **Risks:** silent degradation (a run without AWS guidance looks like a normal run), and
  untrusted content entering the LLM prompt. Mitigations: the prompt treats the baseline as
  data. To do: mark degraded runs in reports, reuse one session, and add a disk cache with
  expiry and backoff.

## Alternatives considered

| Option | Why not |
|---|---|
| Static Well-Architected export in the repo | Goes stale; rejected by the proposal |
| Fine-tuned model | Cost, staleness, no traceability |
| Unified AWS MCP Server | Needs SigV4 auth; add as another source once auth is in place |

## Revisit when

AWS deprecates the Knowledge server in favour of the unified AWS MCP Server, or rate limits bite.
