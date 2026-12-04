# One EC2 instance with a fixed public address, running two containers:
#
#   internet -> :443 Caddy (HTTPS, Let's Encrypt certificate) -> app:8000 (Django)
#
# The instance builds the app's image itself from the public git repository
# (user_data.sh.tftpl), so there's no image registry. There's no SSH: get a
# shell with Session Manager (README).

locals {
  name                    = "${var.app_name}-${var.environment}"
  app_host                = "${var.app_name}.${var.hosted_zone_name}"
  client_secret_parameter = "/${var.app_name}/${var.environment}/oidc-client-secret"
  # The hub client's secret: for inviting people (README).
  hub_client_secret_parameter = "/${var.app_name}/${var.environment}/oidc-hub-client-secret"
}

data "aws_caller_identity" "current" {}

# --- Network: the account's existing VPC and one of its default subnets ------
#
# Terraform only reads these. The default VPC already has an internet gateway
# and public subnets, one per availability zone.

data "aws_vpc" "this" {
  id = var.vpc_id
}

data "aws_subnets" "default" {
  filter {
    name   = "vpc-id"
    values = [data.aws_vpc.this.id]
  }
  filter {
    name   = "default-for-az"
    values = ["true"]
  }
}

locals {
  # Sorted, so the server stays in the same subnet from one plan to the next.
  subnet_id = sort(data.aws_subnets.default.ids)[0]
}

# Web traffic in; anything out (packages, GitHub, Keycloak, Let's Encrypt, SSM).
# Calls out leave from the Elastic IP below, which is the address keycloak-sso
# allows to reach the Admin API.
resource "aws_security_group" "web" {
  name        = local.name
  description = "HTTPS and HTTP for Lets Encrypt and the redirect"
  vpc_id      = data.aws_vpc.this.id

  ingress {
    description = "HTTPS"
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  ingress {
    description = "HTTP: certificate checks, and redirected to HTTPS"
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    description = "Anything out"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

# --- Permissions: Session Manager, and reading the two secrets ----------------

resource "aws_iam_role" "instance" {
  name = local.name
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ec2.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy_attachment" "ssm" {
  role       = aws_iam_role.instance.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_role_policy" "read_client_secret" {
  name = "read-client-secrets"
  role = aws_iam_role.instance.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = "ssm:GetParameter"
      Resource = [
        for p in [local.client_secret_parameter, local.hub_client_secret_parameter] :
        "arn:aws:ssm:${var.aws_region}:${data.aws_caller_identity.current.account_id}:parameter${p}"
      ]
    }]
  })
}

resource "aws_iam_instance_profile" "instance" {
  name = local.name
  role = aws_iam_role.instance.name
}

# --- The server ----------------------------------------------------------------

data "aws_ssm_parameter" "al2023" {
  name = "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64"
}

resource "aws_instance" "app" {
  ami                    = data.aws_ssm_parameter.al2023.value
  instance_type          = var.instance_type
  subnet_id              = local.subnet_id
  vpc_security_group_ids = [aws_security_group.web.id]
  iam_instance_profile   = aws_iam_instance_profile.instance.name

  user_data = templatefile("${path.module}/user_data.sh.tftpl", {
    region                      = var.aws_region
    app_host                    = local.app_host
    git_repo_url                = var.git_repo_url
    git_branch                  = var.git_branch
    keycloak_base_url           = var.keycloak_base_url
    keycloak_realm              = var.keycloak_realm
    oidc_client_id              = var.oidc_client_id
    client_secret_parameter     = local.client_secret_parameter
    keycloak_admin_url          = var.keycloak_admin_url
    hub_client_id               = var.hub_client_id
    hub_managed_group           = var.hub_managed_group
    hub_client_secret_parameter = local.hub_client_secret_parameter
    invite_email_domains        = join(",", var.invite_email_domains)
  })
  # A changed start-up script means a new server. It holds nothing that
  # matters: the database only has sessions and copies of people's names.
  user_data_replace_on_change = true

  metadata_options {
    http_tokens = "required" # IMDSv2 only
  }

  root_block_device {
    volume_size = 20
    volume_type = "gp3"
    encrypted   = true
  }

  # Don't replace the server every time Amazon publishes a new image.
  lifecycle {
    ignore_changes = [ami]
  }

  tags = { Name = local.name }
}

# A fixed public address, so the DNS name, the certificate and Keycloak's
# registered address all stay right.
resource "aws_eip" "app" {
  domain   = "vpc"
  instance = aws_instance.app.id
  tags     = { Name = local.name }
}

data "aws_route53_zone" "this" {
  name         = var.hosted_zone_name
  private_zone = false
}

resource "aws_route53_record" "app" {
  zone_id = data.aws_route53_zone.this.zone_id
  name    = local.app_host
  type    = "A"
  ttl     = 300
  records = [aws_eip.app.public_ip]
}
