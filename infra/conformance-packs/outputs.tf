output "conformance_pack_names" {
  description = "Deployed pack names: pass to `govern conformance collect --pack ...`, or omit to collect all."
  value       = { for k, p in aws_config_conformance_pack.this : k => p.name }
}

output "templates_bucket" {
  value = aws_s3_bucket.templates.id
}
