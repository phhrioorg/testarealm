variable "aws_region" {
  type    = string
  default = "eu-west-2"
}

variable "environment" {
  description = "prod"
  type        = string
  default     = "prod"
  validation {
    condition     = contains(["dev", "prod"], var.environment)
    error_message = "environment must be dev or prod."
  }
}

variable "app_name" {
  description = "Names everything, and is the app's hostname's first label."
  type        = string
  default     = "testarealm"
}

variable "hosted_zone_name" {
  description = "Public Route 53 zone, in this AWS account, that the app's hostname goes in."
  type        = string
  default     = "isitdevops.com"
}

variable "keycloak_base_url" {
  description = "Keycloak's public address, e.g. https://gcu.service.security.gov.uk."
  type        = string
  default     = "https://gcu.service.security.gov.uk"
}

variable "keycloak_realm" {
  type    = string
  default = "testarealm"
}

variable "oidc_client_id" {
  type    = string
  default = "testarealm-client"
}

variable "git_repo_url" {
  description = "Public repository the server builds the app from."
  type        = string
  default     = "https://github.com/phhrioorg/testarealm.git"
}

variable "git_branch" {
  type    = string
  default = "main"
}

variable "vpc_id" {
  description = "Existing VPC to run in (the account's default VPC). Terraform doesn't create or change it."
  type        = string
  default     = "vpc-061d7c029840d6be1"
}

variable "instance_type" {
  type    = string
  default = "t3.small"
}
