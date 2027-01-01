# Runs against a fake AWS provider: no account, credentials or cost.

mock_provider "aws" {
  mock_data "aws_availability_zones" {
    defaults = { names = ["eu-central-1a", "eu-central-1b"] }
  }
  mock_data "aws_ssm_parameter" {
    defaults = { insecure_value = "ami-0123456789abcdef0" }
  }
  mock_resource "aws_eip" {
    defaults = { public_ip = "198.51.100.10" }
  }
  mock_resource "aws_s3_bucket" {
    defaults = { arn = "arn:aws:s3:::eventhub-backups-test" }
  }
}

variables {
  admin_cidr          = "203.0.113.7/32"
  ssh_public_key_path = "tests/test_key.pub"
}

run "only_http_is_public" {
  assert {
    condition     = aws_vpc_security_group_ingress_rule.http.from_port == 80 && aws_vpc_security_group_ingress_rule.http.to_port == 80
    error_message = "The public rule must open port 80 only"
  }
  assert {
    condition     = aws_vpc_security_group_ingress_rule.ssh.cidr_ipv4 == var.admin_cidr
    error_message = "SSH must be limited to admin_cidr"
  }
}

run "server_is_hardened" {
  assert {
    condition     = aws_instance.k3s.metadata_options[0].http_tokens == "required"
    error_message = "IMDSv2 must be required"
  }
  assert {
    condition     = aws_instance.k3s.root_block_device[0].encrypted
    error_message = "The disk must be encrypted"
  }
}

run "server_can_write_only_to_backup_bucket" {
  assert {
    condition = alltrue([
      for statement in jsondecode(aws_iam_role_policy.backups.policy).Statement :
      startswith(statement.Resource, aws_s3_bucket.backups.arn)
    ])
    error_message = "S3 permissions must stay inside the backup bucket"
  }
}

run "only_main_branch_can_push_images" {
  assert {
    condition = (
      jsondecode(aws_iam_role.ci.assume_role_policy).Statement[0].Condition.StringEquals["token.actions.githubusercontent.com:sub"]
      == "repo:${var.github_repository}:ref:refs/heads/main"
    )
    error_message = "Only the main branch of the app repo may use the CI role"
  }
  assert {
    condition = alltrue([
      for statement in jsondecode(aws_iam_role_policy.push_images.policy).Statement :
      statement.Action == "ecr:GetAuthorizationToken" || statement.Resource != "*"
    ])
    error_message = "The CI role may push only to this project's repositories"
  }
}

run "storage_is_private_and_tags_are_immutable" {
  assert {
    condition     = aws_s3_bucket_public_access_block.backups.block_public_policy && aws_s3_bucket_public_access_block.backups.restrict_public_buckets
    error_message = "The backup bucket must block public access"
  }
  assert {
    condition     = alltrue([for repository in aws_ecr_repository.service : repository.image_tag_mutability == "IMMUTABLE"])
    error_message = "Image tags must be immutable"
  }
}

run "inventory_uses_outputs" {
  assert {
    condition     = strcontains(output.ansible_inventory, "[k3s]\n198.51.100.10\n")
    error_message = "The inventory must list the server's public address"
  }
  assert {
    condition     = strcontains(output.ansible_inventory, "backup_bucket=${aws_s3_bucket.backups.bucket}\n")
    error_message = "The inventory must name the backup bucket"
  }
}

run "rejects_ssh_open_to_the_world" {
  command = plan
  variables {
    admin_cidr = "0.0.0.0/0"
  }
  expect_failures = [var.admin_cidr]
}

run "rejects_invalid_admin_cidr" {
  command = plan
  variables {
    admin_cidr = "my-ip"
  }
  expect_failures = [var.admin_cidr]
}
