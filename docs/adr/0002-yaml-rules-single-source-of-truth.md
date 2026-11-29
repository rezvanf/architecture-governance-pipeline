# ADR-0002: YAML rules are the single source of truth

- **Status:** Accepted
- **Date:** 2026-11-29
- **Deciders:** Ferdi
- **Phase(s):** 2, 3, 4

## Context

The same standard ("production databases are Multi-AZ") has to be checked in three places
with different inputs: a design document (prose), a Terraform plan, and live state. If each
phase has its own copy, they drift, and the design review approves what the deployment gate rejects.

## Decision

Each organisational standard is one YAML file in `rules/custom/` with two halves:

- `intent.requires_any`: what the design text must address (Phase 2);
- `checks`: Terraform resource and attribute conditions (Phases 3 and 4).

Each rule also carries `well_architected:` question IDs (e.g. `REL-10`) and a severity.
Policy artefacts (`policies/opa/terraform.rego`) are **generated** from the rules with
`govern policies` and are never edited by hand. The format is defined by `schemas/rule.schema.json`.

## Consequences

- **Positive:** one change updates design review, the pre-deploy gate and runtime audit.
  The rules are readable by non-engineers (risk, compliance).
- **Negative:** the YAML check language is deliberately small (`exists`, `equals`, `gte`,
  `has_companion`, …). Complex logic needs a new condition type in code, plus Rego generation.
- **Risks:** generated Rego goes stale if someone forgets to regenerate. CI must run
  `govern policies` and fail on a diff.

## Alternatives considered

| Option | Why not |
|---|---|
| Hand-written Rego as the source | Unreadable for compliance reviewers; no link to design review |
| Checkov custom checks as the source | Python/YAML tied to one tool, nothing for design-text checks |
| Per-phase rule files | Guaranteed drift |

## Revisit when

Rules need logic the YAML conditions can't express in more than ~20% of new rules.
