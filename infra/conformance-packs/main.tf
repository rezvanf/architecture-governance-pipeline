# Deploys AWS Config conformance packs (AWS sample templates) so the live account is
# continuously evaluated against Well-Architected Security & Reliability, NCSC CAF and
# Data Resiliency. Results are read by `govern conformance collect` and reported by
# Well-Architected question with `govern conformance report`.

locals {
  packs = var.packs != null ? var.packs : {
    for f in fileset("${path.module}/templates", "*.yaml") : trimsuffix(f, ".yaml") => "${path.module}/templates/${f}"
  }
}

data "aws_caller_identity" "current" {}

# ---------------------------------------------------------------- template bucket

resource "aws_s3_bucket" "templates" {
  bucket = var.templates_bucket_name
}

resource "aws_s3_bucket_public_access_block" "templates" {
  bucket                  = aws_s3_bucket.templates.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "templates" {
  bucket = aws_s3_bucket.templates.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm     = "aws:kms"
      kms_master_key_id = var.kms_key_arn
    }
    bucket_key_enabled = true
  }
}

resource "aws_s3_bucket_versioning" "templates" {
  bucket = aws_s3_bucket.templates.id
  versioning_configuration { status = "Enabled" }
}

resource "aws_s3_object" "template" {
  for_each = local.packs
  bucket   = aws_s3_bucket.templates.id
  key      = "conformance-packs/${each.key}.yaml"
  source   = each.value
  etag     = filemd5(each.value)
}

# ---------------------------------------------------------------- conformance packs

resource "aws_config_conformance_pack" "this" {
  for_each        = local.packs
  name            = "${var.name_prefix}-${each.key}"
  template_s3_uri = "s3://${aws_s3_bucket.templates.id}/${aws_s3_object.template[each.key].key}"

  dynamic "input_parameter" {
    for_each = lookup(var.pack_parameters, each.key, {})
    content {
      parameter_name  = input_parameter.key
      parameter_value = input_parameter.value
    }
  }

  depends_on = [aws_config_configuration_recorder_status.this]
}

# ---------------------------------------------------------------- optional recorder

resource "aws_iam_service_linked_role" "config" {
  count            = var.enable_config_recorder ? 1 : 0
  aws_service_name = "config.amazonaws.com"
}

resource "aws_s3_bucket" "config" {
  count  = var.enable_config_recorder ? 1 : 0
  bucket = var.config_delivery_bucket_name
}

resource "aws_s3_bucket_public_access_block" "config" {
  count                   = var.enable_config_recorder ? 1 : 0
  bucket                  = aws_s3_bucket.config[0].id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "config" {
  count  = var.enable_config_recorder ? 1 : 0
  bucket = aws_s3_bucket.config[0].id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm     = "aws:kms"
      kms_master_key_id = var.kms_key_arn
    }
    bucket_key_enabled = true
  }
}

data "aws_iam_policy_document" "config_delivery" {
  count = var.enable_config_recorder ? 1 : 0
  statement {
    sid       = "AWSConfigBucketPermissionsCheck"
    actions   = ["s3:GetBucketAcl", "s3:ListBucket"]
    resources = [aws_s3_bucket.config[0].arn]
    principals {
      type        = "Service"
      identifiers = ["config.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "AWS:SourceAccount"
      values   = [data.aws_caller_identity.current.account_id]
    }
  }
  statement {
    sid       = "AWSConfigBucketDelivery"
    actions   = ["s3:PutObject"]
    resources = ["${aws_s3_bucket.config[0].arn}/AWSLogs/${data.aws_caller_identity.current.account_id}/Config/*"]
    principals {
      type        = "Service"
      identifiers = ["config.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "s3:x-amz-acl"
      values   = ["bucket-owner-full-control"]
    }
    condition {
      test     = "StringEquals"
      variable = "AWS:SourceAccount"
      values   = [data.aws_caller_identity.current.account_id]
    }
  }
}

resource "aws_s3_bucket_policy" "config" {
  count  = var.enable_config_recorder ? 1 : 0
  bucket = aws_s3_bucket.config[0].id
  policy = data.aws_iam_policy_document.config_delivery[0].json
}

resource "aws_config_configuration_recorder" "this" {
  count    = var.enable_config_recorder ? 1 : 0
  name     = "${var.name_prefix}-recorder"
  role_arn = aws_iam_service_linked_role.config[0].arn
  recording_group {
    all_supported                 = true
    include_global_resource_types = true
  }
}

resource "aws_config_delivery_channel" "this" {
  count          = var.enable_config_recorder ? 1 : 0
  name           = "${var.name_prefix}-delivery"
  s3_bucket_name = aws_s3_bucket.config[0].id
  depends_on     = [aws_config_configuration_recorder.this, aws_s3_bucket_policy.config]
}

resource "aws_config_configuration_recorder_status" "this" {
  count      = var.enable_config_recorder ? 1 : 0
  name       = aws_config_configuration_recorder.this[0].name
  is_enabled = true
  depends_on = [aws_config_delivery_channel.this]
}
