# Architecture Decision Log

Significant decisions for the governance pipeline, one record per decision.
Records are **immutable once accepted**: to change a decision, write a new ADR that
supersedes the old one, and set the old one's status to `Superseded by ADR-NNNN`.

| ADR | Decision | Status | Date |
|---|---|---|---|
| [0001](0001-record-architecture-decisions.md) | Record architecture decisions as ADRs | Accepted | 2026-11-29 |
| [0002](0002-yaml-rules-single-source-of-truth.md) | YAML rules are the single source of truth | Accepted | 2026-11-29 |
| [0003](0003-terraform-plan-json-as-iac-contract.md) | Terraform only; validate plan JSON, not HCL | Accepted | 2026-11-29 |
| [0004](0004-opa-conftest-with-python-parity.md) | OPA/Conftest for enforcement, Python validator kept in parity | Accepted | 2026-11-29 |
| [0005](0005-live-guidance-via-aws-knowledge-mcp.md) | Live Well-Architected guidance via AWS Knowledge MCP | Accepted | 2026-11-29 |
| [0006](0006-llm-provider-and-data-classification-gate.md) | Claude Code (Pro) on day 1, Bedrock next; classification gate on all LLM use | Accepted | 2026-11-29 |
| [0007](0007-config-conformance-packs-for-runtime.md) | AWS Config conformance packs for runtime, linked by Well-Architected question ID | Accepted | 2026-11-29 |
| [0008](0008-heuristic-intent-matching.md) | Heuristic intent matching (word-start + negation) as an interim | Accepted | 2026-11-29 |
| [0009](0009-uv-for-python-environments.md) | uv for Python environments and locking | Accepted | 2026-11-29 |

## When to write an ADR

Write one when a change is **hard to reverse, affects more than one phase, changes what
data leaves the machine, or changes what counts as compliant**. Examples: a new policy
engine, a new LLM provider, a change to `config/llm-policy.yaml`, a new rule *format*
(not a new rule), a new runtime data source. You don't need one for a new rule, a bug fix
or a docs change.

## How

1. Copy [`template.md`](template.md) to `NNNN-short-title.md` (next number, kebab-case).
2. Fill it in, with status `Proposed`, and open a PR. Add a row to the table above.
3. When it's approved, set status to `Accepted` and merge.
4. Keep it short: one decision, the forces behind it, and what it costs us.
