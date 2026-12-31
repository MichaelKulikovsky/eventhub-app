# Canonical publishes the ID of its newest Ubuntu 24.04 image under this name
data "aws_ssm_parameter" "ubuntu" {
  name = "/aws/service/canonical/ubuntu/server/24.04/stable/current/amd64/hvm/ebs-gp3/ami-id"
}

resource "aws_key_pair" "admin" {
  key_name   = "${var.project}-admin"
  public_key = trimspace(file(pathexpand(var.ssh_public_key_path)))
}

resource "aws_instance" "k3s" {
  ami                    = data.aws_ssm_parameter.ubuntu.insecure_value
  instance_type          = var.instance_type
  subnet_id              = aws_subnet.public.id
  vpc_security_group_ids = [aws_security_group.k3s.id]
  key_name               = aws_key_pair.admin.key_name
  iam_instance_profile   = aws_iam_instance_profile.k3s.name

  root_block_device {
    volume_type = "gp3"
    volume_size = var.root_volume_size
    encrypted   = true
  }

  metadata_options {
    http_tokens = "required"
    # One extra hop lets pods, such as the backup job, use the server's IAM role
    http_put_response_hop_limit = 2
  }

  tags = { Name = "${var.project}-k3s" }

  lifecycle {
    # A newer Ubuntu image must not replace a running server and its database
    ignore_changes = [ami]
  }
}

# Keeps the same address when the server is stopped to save money
resource "aws_eip" "k3s" {
  instance   = aws_instance.k3s.id
  domain     = "vpc"
  depends_on = [aws_internet_gateway.main]

  tags = { Name = "${var.project}-k3s" }
}
