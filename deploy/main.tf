# The server that runs Bonsai: one EC2 machine behind CloudFront, updated from GitHub Actions.
# Nothing here names an AWS account: whoever runs `terraform apply` owns and pays for everything it creates.

terraform {
  required_version = ">= 1.9"
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 6.0" }
  }
  # shortcut: the state is a local file, enough for one person; move it to an S3 backend when a team applies this.
}

variable "region" {
  type = string
}

variable "repo" {
  type        = string
  description = "owner/name of this repo on GitHub: the server clones it, and only it may deploy"
}

variable "branch" {
  type    = string
  default = "main"
}

provider "aws" {
  region = var.region
  default_tags {
    tags = { Project = "bonsai" }
  }
}

# --- Network: one subnet with a way out to the internet. The way in is the security group below.

resource "aws_vpc" "bonsai" {
  cidr_block           = "10.0.0.0/24"
  enable_dns_hostnames = true # CloudFront reaches the server by name, not by IP
}

resource "aws_subnet" "bonsai" {
  vpc_id     = aws_vpc.bonsai.id
  cidr_block = aws_vpc.bonsai.cidr_block
}

resource "aws_internet_gateway" "bonsai" {
  vpc_id = aws_vpc.bonsai.id
}

resource "aws_route" "internet" {
  route_table_id         = aws_vpc.bonsai.main_route_table_id
  destination_cidr_block = "0.0.0.0/0"
  gateway_id             = aws_internet_gateway.bonsai.id
}

data "aws_ec2_managed_prefix_list" "cloudfront" {
  name = "com.amazonaws.global.cloudfront.origin-facing"
}

resource "aws_security_group" "bonsai" {
  name        = "bonsai"
  description = "Webhooks from CloudFront only. No SSH: people get in with Systems Manager."
  vpc_id      = aws_vpc.bonsai.id
}

# Any CloudFront distribution can reach this port, not only ours: the signature of each webhook is the real lock.
resource "aws_vpc_security_group_ingress_rule" "cloudfront" {
  security_group_id = aws_security_group.bonsai.id
  prefix_list_id    = data.aws_ec2_managed_prefix_list.cloudfront.id
  ip_protocol       = "tcp"
  from_port         = 8644
  to_port           = 8644
}

resource "aws_vpc_security_group_egress_rule" "out" {
  security_group_id = aws_security_group.bonsai.id
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "-1"
}

# --- Server

# Lets Systems Manager run the deploy, and lets the server read its secrets (/bonsai/env) from Parameter Store.
resource "aws_iam_role" "server" {
  name = "bonsai-server"
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Principal = { Service = "ec2.amazonaws.com" }, Action = "sts:AssumeRole" }]
  })
}

resource "aws_iam_role_policy_attachment" "server" {
  role       = aws_iam_role.server.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_instance_profile" "server" {
  name = "bonsai-server"
  role = aws_iam_role.server.name
}

data "aws_ami" "ubuntu" {
  most_recent = true
  owners      = ["099720109477"] # Canonical
  filter {
    name   = "name"
    values = ["ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-amd64-server-*"]
  }
}

resource "aws_instance" "bonsai" {
  ami                    = data.aws_ami.ubuntu.id
  instance_type          = "t3.medium" # 4 GB of memory: the container may use 3
  subnet_id              = aws_subnet.bonsai.id
  vpc_security_group_ids = [aws_security_group.bonsai.id]
  iam_instance_profile   = aws_iam_instance_profile.server.name
  user_data              = templatefile("${path.module}/server.sh", { repo = var.repo, branch = var.branch })
  tags                   = { Name = "bonsai" }

  metadata_options {
    http_tokens = "required"
  }

  root_block_device {
    volume_size = 30
    encrypted   = true
  }

  lifecycle {
    # The disk holds the notes history: a newer Ubuntu image or an edit to server.sh must not replace the server.
    ignore_changes = [ami, user_data]
  }
}

# A fixed address: without it, stopping and starting the server would change the name CloudFront points to.
resource "aws_eip" "bonsai" {
  instance   = aws_instance.bonsai.id
  domain     = "vpc"
  depends_on = [aws_internet_gateway.bonsai]
}

# --- HTTPS address for GitHub, with no domain to buy and no certificate to renew

data "aws_cloudfront_cache_policy" "none" {
  name = "Managed-CachingDisabled"
}

data "aws_cloudfront_origin_request_policy" "all" {
  name = "Managed-AllViewerExceptHostHeader" # passes on the signature and event headers GitHub sends
}

resource "aws_cloudfront_distribution" "bonsai" {
  enabled = true
  comment = "bonsai"

  origin {
    origin_id   = "server"
    domain_name = aws_eip.bonsai.public_dns
    # shortcut: CloudFront talks to the server in plain HTTP inside AWS's network; the signature still stops
    # forged events. Put a certificate on the server (Caddy and a domain) if the event text must stay private there.
    custom_origin_config {
      http_port              = 8644
      https_port             = 443
      origin_protocol_policy = "http-only"
      origin_ssl_protocols   = ["TLSv1.2"]
      origin_read_timeout    = 60 # the receiver answers after it has fetched the PR
    }
  }

  default_cache_behavior {
    target_origin_id         = "server"
    viewer_protocol_policy   = "https-only"
    allowed_methods          = ["GET", "HEAD", "OPTIONS", "PUT", "POST", "PATCH", "DELETE"] # the only set with POST
    cached_methods           = ["GET", "HEAD"]
    cache_policy_id          = data.aws_cloudfront_cache_policy.none.id
    origin_request_policy_id = data.aws_cloudfront_origin_request_policy.all.id
  }

  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  viewer_certificate {
    cloudfront_default_certificate = true
  }
}

# --- Deploy from GitHub Actions: a short-lived login for this repo and branch only, and one fixed command

resource "aws_ssm_document" "deploy" {
  name          = "bonsai-deploy"
  document_type = "Command"
  content = jsonencode({
    schemaVersion = "2.2"
    description   = "Updates Bonsai to the last commit, restarts it and runs its checks"
    mainSteps = [{
      action = "aws:runShellScript"
      name   = "deploy"
      inputs = {
        timeoutSeconds = "1800"
        # The pull comes first, outside the script: a script must not change while it runs.
        runCommand = ["runuser -l bonsai -c 'git -C bonsai pull -q --ff-only && AWS_DEFAULT_REGION=${var.region} bonsai/deploy/update.sh'"]
      }
    }]
  })
}

# An AWS account holds one of these per provider. If this one exists already, adopt it instead of creating it:
#   terraform import aws_iam_openid_connect_provider.github arn:aws:iam::<account>:oidc-provider/token.actions.githubusercontent.com
resource "aws_iam_openid_connect_provider" "github" {
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
}

resource "aws_iam_role" "deploy" {
  name = "bonsai-deploy"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Federated = aws_iam_openid_connect_provider.github.arn }
      Action    = "sts:AssumeRoleWithWebIdentity"
      Condition = { StringEquals = {
        "token.actions.githubusercontent.com:aud" = "sts.amazonaws.com"
        "token.actions.githubusercontent.com:sub" = "repo:${var.repo}:ref:refs/heads/${var.branch}"
      } }
    }]
  })
}

resource "aws_iam_role_policy" "deploy" {
  role = aws_iam_role.deploy.name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = "ssm:SendCommand", Resource = [aws_ssm_document.deploy.arn, aws_instance.bonsai.arn] },
      { Effect = "Allow", Action = "ssm:GetCommandInvocation", Resource = "*" },
    ]
  })
}

output "webhook_url" {
  value = "https://${aws_cloudfront_distribution.bonsai.domain_name}/webhook"
}

# The three values .github/workflows/deploy.yml reads from the repo settings.
output "github_settings" {
  value = {
    "secret AWS_DEPLOY_ROLE" = aws_iam_role.deploy.arn
    "variable AWS_REGION"    = var.region
    "variable AWS_SERVER_ID" = aws_instance.bonsai.id
  }
}
