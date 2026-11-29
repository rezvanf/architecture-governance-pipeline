# Order Processing Service — sample baseline for the governance pipeline.
# examples/terraform/plan.json is the matching `terraform show -json plan.out` output
# (hand-made so the examples work without AWS credentials).

terraform {
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 5.0" }
  }
}

provider "aws" {
  region = "eu-west-2"
  default_tags {
    tags = {
      CostCentre  = "1234"
      Owner       = "payments-platform"
      Environment = "production"
    }
  }
}

resource "aws_kms_key" "data" {
  description         = "Order service data key"
  enable_key_rotation = true
}

resource "aws_s3_bucket" "invoices" {
  bucket = "orders-invoices-prod"
}

resource "aws_s3_bucket_server_side_encryption_configuration" "invoices" {
  bucket = aws_s3_bucket.invoices.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm     = "aws:kms"
      kms_master_key_id = aws_kms_key.data.arn
    }
  }
}

resource "aws_s3_bucket_public_access_block" "invoices" {
  bucket                  = aws_s3_bucket.invoices.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_db_instance" "orders" {
  identifier                  = "orders-prod"
  engine                      = "postgres"
  instance_class              = "db.t4g.medium"
  allocated_storage           = 50
  storage_encrypted           = true
  kms_key_id                  = aws_kms_key.data.arn
  multi_az                    = false # violates ORG-REL-001
  backup_retention_period     = 7
  username                    = "app"
  manage_master_user_password = true
  skip_final_snapshot         = false
}
