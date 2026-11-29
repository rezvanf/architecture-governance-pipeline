# ADR-0007: AWS Config conformance packs for runtime, linked by Well-Architected question ID

- **Status:** Accepted
- **Date:** 2026-11-29
- **Deciders:** Ferdi
- **Phase(s):** 4

## Context

The Well-Architected Framework is questions and best practices, not executable checks. AWS
publishes Config conformance packs that map managed Config rules to Well-Architected
questions. Only the **Security** and **Reliability** pillars have one. UK-relevant packs exist
(NCSC CAF, NCSC Cloud Security Principles), as do resilience packs. These are AWS *samples*:
they don't by themselves make anyone compliant.

## Decision

- Deploy Well-Architected Security, Well-Architected Reliability, NCSC CAF and Data Resiliency
  with `infra/conformance-packs` (Terraform). Templates go through a private, KMS-encrypted S3 bucket.
- `govern conformance sync` downloads templates and builds `config/conformance-mapping.json`
  (Config rule → question IDs) from AWS's docs tables. Both are committed and reviewed as diffs.
  A failed sync never overwrites a good mapping.
- Custom rules carry the same question-level IDs (`REL-10`), so design, plan and runtime
  findings line up in reports.
- Cost, performance and operational-excellence pillars are covered by custom rules and `analyze --llm`.

## Consequences

- **Positive:** AWS-maintained runtime checks, with a single Well-Architected view across all phases.
- **Negative:** AWS Config cost (per rule evaluation and configuration item); four packs add
  a few hundred rules. Parameters and regional availability need reviewing per pack.
- **Risks:** an unpinned template source (GitHub `master`); single-account collection.
  Follow-ups: pin to a commit and checksum; move to organisation conformance packs from a
  delegated admin account, with a Config aggregator for collection; consider Security Hub as
  the findings hub.

## Alternatives considered

| Option | Why not |
|---|---|
| Write runtime checks ourselves | Reinvents AWS-maintained rules |
| Security Hub FSBP only | Security only; no Well-Architected question mapping |
| AWS Audit Manager | Worth evaluating for evidence collection; not yet assessed |

## Revisit when

Rolling out beyond a pilot account, or Config costs exceed budget.
