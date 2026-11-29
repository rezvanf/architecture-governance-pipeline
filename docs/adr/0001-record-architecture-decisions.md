# ADR-0001: Record architecture decisions as ADRs

- **Status:** Accepted
- **Date:** 2026-11-29
- **Deciders:** Ferdi (project owner)
- **Phase(s):** cross-cutting

## Context

This pipeline makes compliance decisions in a regulated wealth-management environment.
Auditors and new team members will ask *why* it works the way it does: why Terraform plans
and not HCL, why some designs may not go to an LLM, why a given control maps to REL-10.
Decisions so far were made in conversation and would otherwise be lost.

## Decision

Keep an Architecture Decision Log in `docs/adr/`, using the lightweight format in
`template.md`. ADRs are immutable once accepted; changes are made by superseding them.
`CLAUDE.md` tells AI assistants to read the relevant ADRs before changing anything they cover.

## Consequences

- **Positive:** decisions are traceable and reviewable in PRs, onboarding gets faster, and
  audit questions have written answers.
- **Negative:** a small overhead per significant change.
- **Risks:** the ADRs drift from the code. To limit that, PRs that change an ADR's area
  must reference the ADR or add a new one.

## Alternatives considered

| Option | Why not |
|---|---|
| Wiki / Confluence page | Lives apart from the code and isn't reviewed in the same PR |
| Comments in code | Explain *how*, not *why we chose this over alternatives* |

## Revisit when

The team adopts an organisation-wide decision-record standard.
