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

variable "keycloak_admin_url" {
  description = "Keycloak's Admin API address, e.g. https://gcuadmins.gcu.service.security.gov.uk. Pairs with keycloak_base_url."
  type        = string
  default     = "https://gcuadmins.gcu.service.security.gov.uk"
}

variable "hub_client_id" {
  description = "The app's client in user-hub, for invites."
  type        = string
  default     = "testarealm-hub"
}

variable "hub_managed_group" {
  description = "The user-hub group the hub accounts the app creates go in."
  type        = string
  default     = "testarealm-client-managed"
}

variable "invite_email_domains" {
  description = "Who the app's admins may invite: addresses at these domains or their subdomains. Anyone invited gets a user-hub sign-in."
  type        = list(string)
  default     = ["gov.uk"]
  validation {
    condition     = length(var.invite_email_domains) > 0 && alltrue([for d in var.invite_email_domains : can(regex("^[a-z0-9.-]+\\.[a-z]+$", d))])
    error_message = "List at least one domain, in lower case, such as gov.uk."
  }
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
