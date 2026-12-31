resource "aws_ecr_repository" "service" {
  for_each = var.ecr_repositories

  name                 = "${var.project}-${each.key}"
  image_tag_mutability = "IMMUTABLE" # a commit SHA always means the same image
  force_delete         = true        # lets terraform destroy remove everything

  image_scanning_configuration {
    scan_on_push = true
  }
}

resource "aws_ecr_lifecycle_policy" "service" {
  for_each = aws_ecr_repository.service

  repository = each.value.name
  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Keep only the newest images"
      selection = {
        tagStatus   = "any"
        countType   = "imageCountMoreThan"
        countNumber = var.ecr_images_to_keep
      }
      action = { type = "expire" }
    }]
  })
}

# Bucket names are global, so AWS adds a unique suffix to the prefix.
# S3 encrypts new objects by default.
resource "aws_s3_bucket" "backups" {
  bucket_prefix = "${var.project}-backups-"
  force_destroy = true # lets terraform destroy remove everything
}

resource "aws_s3_bucket_public_access_block" "backups" {
  bucket = aws_s3_bucket.backups.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}
