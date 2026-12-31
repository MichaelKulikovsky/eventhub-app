variable "project" {
  description = "Name prefix for every resource"
  type        = string
  default     = "eventhub"
}

variable "region" {
  description = "AWS region to deploy into"
  type        = string
  default     = "eu-central-1"
}

variable "vpc_cidr" {
  description = "Address range of the VPC"
  type        = string
  default     = "10.0.0.0/16"
}

variable "public_subnet_cidr" {
  description = "Address range of the public subnet, inside vpc_cidr"
  type        = string
  default     = "10.0.1.0/24"
}

variable "admin_cidr" {
  description = "The only address range allowed to connect over SSH, usually your own IP as x.x.x.x/32"
  type        = string

  validation {
    condition     = can(cidrhost(var.admin_cidr, 0)) && !endswith(var.admin_cidr, "/0")
    error_message = "admin_cidr must be a valid CIDR such as 203.0.113.7/32, and may not be open to the whole internet."
  }
}

variable "instance_type" {
  description = "EC2 type of the k3s server. k3s, ArgoCD and MongoDB together need about 4 GB of memory"
  type        = string
  default     = "t3.medium"
}

variable "root_volume_size" {
  description = "Disk size of the k3s server in GB"
  type        = number
  default     = 30
}

variable "ssh_public_key_path" {
  description = "Public key installed on the server. Ansible connects with the matching private key"
  type        = string
  default     = "~/.ssh/id_rsa.pub"
}

variable "ecr_repositories" {
  description = "Services that get an image repository"
  type        = set(string)
  default     = ["api", "web", "backup"]
}

variable "ecr_images_to_keep" {
  description = "Older images are deleted from ECR to save storage"
  type        = number
  default     = 10
}

variable "github_repository" {
  description = "App repo whose main branch may push images, as owner@owner-id/repo@repo-id. Shown by: gh api repos/<owner>/<repo>/actions/oidc/customization/sub"
  type        = string
  default     = "MichaelKulikovsky@264185284/eventhub-app@1519611460"
}
