variable "name_prefix" {
  description = "Prefix for conformance pack and bucket names."
  type        = string
  default     = "governance"
}

variable "packs" {
  description = <<-EOT
    Packs to deploy: pack id => template file. Default: every *.yaml in ./templates,
    which `govern conformance sync` fills from config/conformance-packs.yaml.
  EOT
  type        = map(string)
  default     = null
}

variable "pack_parameters" {
  description = "Optional template parameters per pack id, e.g. { ncsc-caf = { IamPasswordPolicyParamMinimumPasswordLength = \"14\" } }."
  type        = map(map(string))
  default     = {}
}

variable "templates_bucket_name" {
  description = "Name of the private S3 bucket created to hold the pack templates (packs are too large for template_body)."
  type        = string
}

variable "enable_config_recorder" {
  description = <<-EOT
    Create an AWS Config recorder and delivery channel in this account/region.
    Leave false if Config is already recording (e.g. AWS Control Tower or an existing setup):
    an account/region can only have one recorder.
  EOT
  type        = bool
  default     = false
}

variable "config_delivery_bucket_name" {
  description = "Delivery bucket for the Config recorder (only used when enable_config_recorder = true)."
  type        = string
  default     = null
}

variable "kms_key_arn" {
  description = "Optional customer-managed KMS key for the buckets. Default: the AWS-managed aws/s3 key."
  type        = string
  default     = null
}
