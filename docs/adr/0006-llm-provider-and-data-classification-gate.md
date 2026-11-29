# ADR-0006: Claude Code (Pro) on day 1, Bedrock next; classification gate on all LLM use

- **Status:** Accepted
- **Date:** 2026-11-29
- **Deciders:** Ferdi (compliance sign-off required for any widening)
- **Phase(s):** 2

## Context

`analyze --llm` sends the **whole design document** to a model. The owner has a personal
Claude Pro plan (consumer terms) and no API key. The firm is a regulated wealth manager:
designs can describe client-data systems, so where they are processed is a compliance decision.
Bedrock in the firm's own AWS account gives IAM control, AWS billing and data residency.

## Decision

1. **Day 1:** provider `claude-code` runs `claude -p` with the user's Claude Code login.
2. **Day 2:** add a `bedrock` provider, which becomes the default for real designs.
3. **Gate:** every LLM call is checked against `config/llm-policy.yaml`. The design's
   `Classification:` must be in the provider's allowed list, or the run is refused before
   anything is sent (exit 3). Unclassified means refused. Day-1 policy for `claude-code`:
   `public`, `synthetic` only.
4. **Lock-down:** `claude -p` runs with:
   - `--tools ""`;
   - no MCP servers (`--strict-mcp-config` with an empty config);
   - no user settings (`--setting-sources project,local`);
   - no slash commands, one turn, an empty working folder, and `ANTHROPIC_API_KEY` removed.

   An unsupported flag stops the run; there's no unlocked fallback.
5. LLM findings are advisory (`"source": "llm"`).

## Consequences

- **Positive:** usable today at no extra cost; real data can't leak through this tool by accident.
- **Negative:** real designs get rule-based review only until Bedrock lands. The Pro plan's
  Agent SDK credit limits volume.
- **Risks:** someone edits `llm-policy.yaml` to allow more. Any change to that file needs a
  new ADR and compliance approval. Also, LLM findings currently count towards pass/fail.
  Exclude them from the gate (follow-up).

## Alternatives considered

| Option | Why not |
|---|---|
| Anthropic API key | Separate billing; same data question as Pro; kept as an option |
| No LLM | Loses Well-Architected reasoning beyond the custom rules |
| Bedrock from day 1 | Preferred, but needs account setup and approvals first |

## Revisit when

Bedrock is approved: write an ADR that supersedes points 1–2 and widens the policy for `bedrock`.
