output "artifacts_bucket" {
  value       = aws_s3_bucket.artifacts.bucket
  description = "DVC remote and MLflow artifact store"
}

output "broker_endpoints" {
  value = aws_mq_broker.events.instances[*].endpoints
}

output "ecr_repository" {
  value = aws_ecr_repository.service.repository_url
}
