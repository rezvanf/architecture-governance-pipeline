# Automated Architecture Governance Pipeline

Validates cloud architecture designs against the AWS Well-Architected Framework and
organization-specific standards — from the first Markdown proposal through to
continuous runtime compliance. Infrastructure is defined in **Terraform**: plans are
checked before `apply`, and state is audited afterwards.

See [docs/design-proposal.md](docs/design-proposal.md) for the full proposal.

```mermaid
flowchart LR
    A[Design proposal<br/>Markdown] --> B[Phase 1<br/>Ingestion & parsing]
    B -->|DesignMetadata JSON| C[Phase 2<br/>Intent analysis]
    R[(Custom rules<br/>repository)] --> AG
    MCP[AWS MCP servers] --> AG[Aggregation layer]
    AG --> C
    C -->|Risk profile| D[Phase 3<br/>Policy-as-code]
    D -->|OPA / Conftest| T[Terraform plan tests]
    D --> E[Phase 4<br/>Runtime audit]
    L[Terraform state<br/>after refresh] --> E
    E -->|Drift report| F[Remediation]
```

> **Contributing / using an AI assistant?** Read [CLAUDE.md](CLAUDE.md). Design decisions are in the
> [Architecture Decision Log](docs/adr/README.md).

> **Which command do I run?** See [docs/analyze-vs-mcp-check.md](docs/analyze-vs-mcp-check.md): `analyze` reviews a design, while `mcp-check` only tests the connection to AWS.

## Repository layout

| Path | Purpose |
|---|---|
| `src/governance/ingestion/` | Phase 1 — Markdown parser → `DesignMetadata` |
| `src/governance/analysis/` | Phase 2 — rules repository, MCP aggregation layer, evaluators (rule-based + LLM) |
| `src/governance/policy/` | Phase 3 — translates rules into OPA Rego (Conftest); checks Terraform plans |
| `src/governance/audit/` | Phase 4 — compares live Terraform state against the approved baseline |
| `src/governance/terraform.py` | Loads `terraform show -json` output (plans and state) |
| `src/governance/checks.py` | Shared attribute-check engine used by Phases 3 and 4 |
| `rules/custom/` | Organization-specific rules (YAML) — the internal rules repository |
| `schemas/` | JSON Schemas for design metadata and rules |
| `config/aggregator.yaml` | MCP servers the aggregation layer connects to |
| `examples/` | Sample design; `examples/terraform/` holds `main.tf`, its plan JSON and a drifted live state |
| `policies/opa/` | Generated Rego for Conftest (output of `govern policies`) |
| `config/conformance-packs.yaml` | AWS Config conformance packs to deploy (Well-Architected, NCSC CAF, Data Resiliency) |
| `infra/conformance-packs/` | Terraform module that deploys the packs |
| `src/governance/conformance.py` | Pack sync, compliance collection and Well-Architected report |

## Quick start

```bash
uv sync --all-extras        # creates .venv, installs everything, writes uv.lock

# Phase 1 — extract metadata from a design
# (new designs: copy templates/design-template.md; --strict fails if it isn't followed)
uv run govern ingest examples/sample-design.md -o build/metadata.json --strict

# Phase 2 — risk profile against custom rules (+ LLM if configured)
uv run govern analyze examples/sample-design.md

# Phase 3 — generate Rego and test a Terraform plan before apply
uv run govern policies -o policies/
uv run govern validate examples/terraform/plan.json

# Phase 4 — compare live state with the approved plan
uv run govern drift examples/terraform/plan.json examples/terraform/live-state.json
```

Install uv with `winget install astral-sh.uv` (Windows) or see https://docs.astral.sh/uv/. `uv run` uses the project `.venv` automatically. Commit `uv.lock` so everyone gets the same versions.

Without uv: `python -m governance.cli ...` with `PYTHONPATH=src`.

## Terraform workflow

```bash
# Phase 3: before apply
terraform plan -out plan.out
terraform show -json plan.out > plan.json
uv run govern validate plan.json                      # built-in check, exit 1 on violations
conftest test plan.json --policy policies/opa          # same rules, via OPA (e.g. in CI)

# Phase 4: after apply, on a schedule (read-only: never writes state)
terraform plan -refresh-only -out drift.out            # Terraform's own view of all drift
terraform show -json drift.out > live.json
uv run govern drift baseline.json live.json            # governed attributes + rule breaches
```

Use the **plan JSON**, not the `.tf` files: it has variables, modules and provider defaults
resolved. Values Terraform only knows after apply (e.g. a KMS key ARN) are listed under
`unverified` rather than failing the check. `baseline.json` is the approved plan or the state
just after the approved apply (`terraform show -json`). See [ADR-0003](docs/adr/0003-terraform-plan-json-as-iac-contract.md).

## Conformance packs (runtime)

AWS Config conformance packs add AWS's own Well-Architected Security and Reliability checks, NCSC CAF and
Data Resiliency to Phase 4. Results are reported by Well-Architected question (e.g. REL-10), the same IDs
your custom rules carry in `well_architected:`. See [docs/conformance-packs.md](docs/conformance-packs.md).

```bash
uv run govern conformance sync                                   # templates + rule-to-question mapping
uv run govern conformance collect -o reports/conformance-snapshot.json
uv run govern conformance report reports/conformance-snapshot.json -o reports/conformance.md
```

## Live AWS MCP servers

Phase 2 can pull live AWS Well-Architected guidance from the AWS Knowledge MCP server
(remote, no credentials) and, optionally, the Well-Architected Security MCP server.
See [CONNECTING-AWS-MCP.md](CONNECTING-AWS-MCP.md).

```bash
uv sync --extra mcp
uv run govern mcp-check --query rds --pillar reliability
uv run govern analyze examples/sample-design.md --llm --pillars security,reliability
```

## LLM providers

`--llm` sends the design and the combined baseline to Claude. Choose how with `--llm-provider`
(or the `GOVERN_LLM_PROVIDER` environment variable):

| Provider | Auth | Notes |
|---|---|---|
| `claude-code` (default) | Your Claude Code login, e.g. a Claude Pro plan | Runs `claude -p`. No API key. Usage comes from the plan's Agent SDK credit. |
| `anthropic-api` | `ANTHROPIC_API_KEY` | Billed separately from Pro via the Claude Console. Needs `uv sync --extra llm`. |
| `bedrock` | AWS IAM | Planned (day 2). |

**Data gate:** `--llm` only sends designs whose `Classification:` is allowed for the provider in
`config/llm-policy.yaml` (day 1: `public` and `synthetic` for `claude-code`). Anything else is
refused before it leaves the machine. Claude Code also runs locked down, with no tools, no MCP and no
personal settings. See [docs/data-flow.md](docs/data-flow.md).

For `claude-code`: install Claude Code, run `claude` once and log in with your Pro account.
**Do not set `ANTHROPIC_API_KEY`**. The pipeline strips it from the `claude -p` call anyway,
so Claude Code can't switch to API billing. Pick a model with `--model sonnet` or `--model opus`.

```bash
uv run govern analyze examples/sample-design.md --llm --pillars security,reliability
```

## Running tests

```bash
uv run python -m unittest discover -s tests -t . -v
```

`tests/fixtures/plans/` holds Terraform plan fixtures (root, module, `count`, `for_each`,
deletes, unknown values) with the expected violations. `test_policy_parity` checks that the Python
validator **and** the generated Rego return exactly those. The Rego half runs when `opa` is on
PATH, so install OPA in CI. Without it, the test reports itself as skipped rather than
passing. To add a case, edit `tests/fixtures/build_plans.py` and run it.

## Writing a custom rule

Each file in `rules/custom/` holds one rule. A rule has two halves:

- **`intent`** — what the *design document* must say (Phase 2). If the design mentions a
  matching resource but none of the `requires_any` terms, a finding is raised. Terms match
  whole words from the start (`encrypt` matches "encryption", `sse` doesn't match "assess").
  A negated mention ("encryption is **not** required", "**no** backups") doesn't count and is
  quoted in the finding. Rules a design satisfies are listed under `addressed`, with the
  sentence that satisfied them.
- **`checks`** — what the *Terraform plan and live state* must satisfy (Phases 3–4),
  using Terraform resource types and attribute names.

```yaml
id: ORG-REL-001
title: Run production databases across multiple AZs
pillar: reliability
severity: high
applies_to: [rds]
intent:
  requires_any: [multi-az, availability zones, standby]
checks:
  - tf_type: aws_db_instance
    attribute: multi_az
    condition: equals
    value: true
remediation: Set multi_az = true on aws_db_instance.
well_architected: [REL-10]   # links findings to the Well-Architected question
```

- **Conditions:** `exists`, `equals`, `not_equals`, `in`, `gte`, `lte`, and `has_companion`.
- **Nested blocks:** use list indices, e.g. `point_in_time_recovery.0.enabled`.
- **Tags:** check `tags_all.<Key>`, so tags from the provider's `default_tags` count.
- **`has_companion`:** for the AWS provider's split resources. An S3 bucket passes only if a
  companion resource points at it:

```yaml
  - tf_type: aws_s3_bucket
    condition: has_companion
    companion: aws_s3_bucket_public_access_block
    link: bucket          # the companion's argument that references the bucket
```

Rules and policies: the YAML rules are the source of truth; `policies/opa/terraform.rego`
is generated from their `checks` with `govern policies`. Never edit the Rego by hand.

## Status

| Phase | State |
|---|---|
| 1. Ingestion | Working — heuristic Markdown parser |
| 2. Analysis | Rule-based evaluator working; live AWS Knowledge MCP connected; LLM evaluator via Claude Code (Pro login) or the Anthropic API |
| 3. Policy-as-code | Terraform plan validation working; Rego generated for Conftest (not yet run against OPA) |
| 4. Runtime audit | Drift between approved plan and live Terraform state working; conformance-pack module and Well-Architected report built (not yet deployed); scheduling to be added |

## Next steps (from the proposal)

1. **Define custom schemas** — replace the sample rules in `rules/custom/` with your organization's standards.
2. **Establish baseline** — run `govern ingest` on a real design and refine `ingestion/parser.py`.
3. **Policy engine** — decided: Terraform plans checked with OPA/Conftest in CI. Next: wire `conftest test` into the pipeline that runs `terraform plan`.
