# ADR-0003: Terraform only; validate plan JSON, not HCL

- **Status:** Accepted (supersedes the original CloudFormation implementation)
- **Date:** 2026-11-29
- **Deciders:** Ferdi
- **Phase(s):** 3, 4

## Context

The team's infrastructure is Terraform (AWS provider v5, split S3 resources such as
`aws_s3_bucket_public_access_block`). The first version of the pipeline targeted
CloudFormation. Static HCL scanning misses values set by variables, modules, `count` /
`for_each` and provider defaults.

## Decision

- Support Terraform only. CloudFormation support was removed.
- Phase 3 validates `terraform show -json plan.out` (the plan JSON contract), not `.tf` files.
- Phase 4 compares the approved baseline with live state from
  `terraform plan -refresh-only -out drift.out` then `terraform show -json drift.out`.
  It **never** runs `terraform apply -refresh-only` in the pipeline, because that writes state.
- Rules use Terraform types and attributes. Split resources are handled by `has_companion`.
  Tags are checked on `tags_all`, so `default_tags` count.
- Values Terraform only knows after apply are reported as `unverified`, not failed.

## Consequences

- **Positive:** checks see the real, resolved configuration, including modules and `count`/`for_each`.
- **Negative:** validation needs a successful `terraform plan`, so it needs provider
  credentials in CI. Unknown-at-plan values can't be verified before apply.
- **Risks:** plan JSON format changes between Terraform versions. The fixtures in
  `tests/fixtures/plans/` are the contract; regenerate them when upgrading Terraform.

## Alternatives considered

| Option | Why not |
|---|---|
| Keep CloudFormation alongside | Nobody uses it; double maintenance |
| Scan HCL only | Misses resolved values; many false positives and negatives |
| Terraform Cloud/Sentinel | Licensing, and it ties policy to one platform |

## Revisit when

The organisation adopts another IaC tool (CDK, OpenTofu with an incompatible plan format).
