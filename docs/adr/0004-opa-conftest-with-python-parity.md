# ADR-0004: OPA/Conftest for enforcement, Python validator kept in parity

- **Status:** Accepted
- **Date:** 2026-11-29
- **Deciders:** Ferdi
- **Phase(s):** 3, 4

## Context

The pre-deploy gate should run in standard tooling the platform team already trusts, in
CI before `terraform apply`. Engineers also need a fast local check that works without
extra binaries, and Phase 4 needs the same logic on state. Two engines implementing the same
rules will disagree unless something forces them to agree. A review found exactly that:
`count`/`for_each` and module resources were handled wrongly.

## Decision

- Enforcement in CI uses **OPA via Conftest**: `conftest test plan.json --policy policies/opa`.
  The Rego is generated from the rules (ADR-0002) as package `main`.
- The built-in Python validator (`govern validate`) stays for local runs and Phase 4.
- **Parity is a test, not a hope:** `tests/fixtures/plans/` holds plan fixtures with
  expected violations. `tests/test_policy_parity.py` requires the Python validator *and*
  the Rego (through `opa eval`) to return exactly those. CI must install OPA, so the parity
  test runs rather than being skipped.

## Consequences

- **Positive:** standard, auditable enforcement, and divergence is caught by tests.
- **Negative:** every new condition type has to be implemented twice, plus a fixture.
- **Risks:** a fixture set that doesn't cover a new pattern. Rule of thumb: every bug fix
  adds a fixture.

## Alternatives considered

| Option | Why not |
|---|---|
| Python only | Not standard in CI; harder for the platform team to trust |
| Rego only (`opa eval` everywhere) | Adds a binary dependency to every local run; viable later |
| Checkov | Excellent ready-made coverage, *complementary* (see review); doesn't express our org rules |
| cfn-guard | CloudFormation-centric (ADR-0003) |

## Revisit when

Keeping parity costs more than requiring OPA locally. Then switch `validate` to call `opa eval`.
