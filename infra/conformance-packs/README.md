# Conformance packs module

Deploys AWS Config conformance packs from `./templates` (filled by `govern conformance sync`).

```hcl
module "conformance_packs" {
  source                = "../../infra/conformance-packs"
  name_prefix           = "governance"
  templates_bucket_name = "acme-governance-conformance-templates-eu-west-2"

  # Only if AWS Config isn't already recording in this account/region:
  # enable_config_recorder      = true
  # config_delivery_bucket_name = "acme-config-delivery-eu-west-2"
}
```

Templates are uploaded to a private, KMS-encrypted bucket because the packs are larger
than `template_body` allows. Each pack becomes `aws_config_conformance_pack.<id>`.

Before you apply:

- **Recorder:** AWS Config must be recording in the account and region. If AWS Control Tower or
  another setup already runs a recorder, leave `enable_config_recorder = false`.
- **Review the templates.** They are AWS samples. Some rules need parameters
  (`pack_parameters`), and a few may not be available in `eu-west-2`.
- **Cost:** AWS Config charges per rule evaluation and per configuration item recorded.
  Four packs add a few hundred rules. Check the pricing for your volumes before you deploy to every account.
