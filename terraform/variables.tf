variable "aws_region" {
  type    = string
  default = "eu-west-2"
}

variable "environment" {
  description = "dev (non-production Keycloak) or prod."
  type        = string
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
}

variable "keycloak_base_url" {
  description = "Keycloak's public address, e.g. https://gcu.nonprod.security.gov.uk."
  type        = string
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

variable "instance_type" {
  type    = string
  default = "t3.small"
}
