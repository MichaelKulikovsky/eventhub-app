output "k3s_public_ip" {
  description = "Public address of the k3s server"
  value       = aws_eip.k3s.public_ip
}

output "website_url" {
  description = "Address of the website once the cluster is running"
  value       = "http://${aws_eip.k3s.public_ip}"
}

output "ecr_repository_urls" {
  description = "Image repository of each service"
  value       = { for name, repository in aws_ecr_repository.service : name => repository.repository_url }
}

output "backup_bucket" {
  description = "S3 bucket for database backups"
  value       = aws_s3_bucket.backups.bucket
}

output "ansible_inventory" {
  description = "Inventory for Ansible: terraform output -raw ansible_inventory > ../ansible/inventory.ini"
  value       = <<-EOT
    [k3s]
    ${aws_eip.k3s.public_ip}

    [k3s:vars]
    ansible_user=ubuntu
    ansible_ssh_private_key_file=${trimsuffix(var.ssh_public_key_path, ".pub")}
    aws_region=${var.region}
  EOT
}
