output "app_url" {
  value = "https://${local.app_host}/"
}

output "public_ip" {
  value = aws_eip.app.public_ip
}

output "instance_id" {
  value = aws_instance.app.id
}

output "aws_region" {
  value = var.aws_region
}

output "client_secret_parameter" {
  description = "SSM parameter (SecureString) to put testarealm-client's secret in."
  value       = local.client_secret_parameter
}

output "hub_client_secret_parameter" {
  description = "SSM parameter (SecureString) to put testarealm-hub's secret in."
  value       = local.hub_client_secret_parameter
}
