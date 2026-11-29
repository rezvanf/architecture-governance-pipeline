# AWS Config conformance packs (runtime, Phase 4)

Your custom rules cover what's specific to your firm. Conformance packs add AWS's own
ready-made runtime checks, evaluated continuously by AWS Config in each account.

| Pack | Framework | Why it's here |
|---|---|---|
| Well-Architected Security Pillar | Well-Architected | AWS's mapping of SEC questions to Config rules |
| Well-Architected Reliability Pillar | Well-Architected | AWS's mapping of REL questions to Config rules |
| NCSC Cyber Assessment Framework | NCSC CAF | UK standard; maps to CAF controls |
| Data Resiliency | – | Backups and recovery; no control table, so it's linked to Well-Architected IDs by rule name |

Security and Reliability are the only Well-Architected pillars with an AWS pack. Cost,
performance and operational excellence are covered by your custom rules and by
`analyze --llm`. The packs are AWS **samples**: they don't by themselves make you
compliant with any standard. The pack list lives in `config/conformance-packs.yaml`.

## 1. Sync templates and the mapping

```bash
uv run govern conformance sync
```

This downloads each pack's template into `infra/conformance-packs/templates/` and builds
`config/conformance-mapping.json` from AWS's docs tables. That file maps each Config rule to
the questions or controls it supports, e.g. `rds-multi-az-support → REL-10`.
**Commit both and review the diff** whenever you re-sync, so changes from AWS are approved like any other change.

## 2. Deploy with Terraform

```hcl
module "conformance_packs" {
  source                = "./infra/conformance-packs"
  templates_bucket_name = "acme-governance-conformance-templates-eu-west-2"
  # enable_config_recorder = true   # only if AWS Config isn't already recording here
}
```

See `infra/conformance-packs/README.md` for the recorder, parameters and cost notes.

## 3. Report by Well-Architected question

```bash
uv sync --extra aws
uv run govern conformance collect -o reports/conformance-snapshot.json     # needs AWS credentials
uv run govern conformance report reports/conformance-snapshot.json -o reports/conformance.md
uv run govern conformance report reports/conformance-snapshot.json --framework ncsc-caf -o reports/ncsc-caf.md
```

The report lists each Well-Architected question with failing Config rules (e.g. **REL-10**),
the rules, and how many resources fail. Failing rules with no mapping are listed separately.
Exit code 1 means something is non-compliant.

`collect` needs read-only access to AWS Config: `config:DescribeConformancePacks`,
`config:GetConformancePackComplianceDetails` and `config:DescribeConfigRules`.

Try it offline with the sample: `uv run govern conformance report examples/conformance/sample-snapshot.json`
(results appear under "no mapping" until you've run `sync`).

## How it lines up with your own rules

Custom rules carry the same IDs in `well_architected:` (e.g. `ORG-REL-001` → `REL-10`), and
`analyze` / `validate` / `drift` include them in their findings. A design finding, a
Terraform plan failure and a live Config failure for the same problem all point to **REL-10**.
