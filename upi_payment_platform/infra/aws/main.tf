# Reference AWS Production Infrastructure (Terraform)
# Provisions VPC, Encrypted RDS PostgreSQL 16, Secrets Manager placeholders, and ECS Cluster.
# Review CIDR ranges, backup retention, and KMS policies with your security/cloud team before applying.

terraform {
  required_version = ">= 1.7.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.80"
    }
  }
}

provider "aws" {
  region = var.aws_region
}

variable "aws_region" {
  type    = string
  default = "ap-south-1" # Mumbai region for low-latency India UPI & RBI data residency
}

variable "environment" {
  type    = string
  default = "production"
}

variable "db_master_username" {
  type    = string
  default = "upipay_admin"
}

variable "db_master_password" {
  type      = string
  sensitive = true
}

resource "aws_vpc" "main" {
  cidr_block           = "10.20.0.0/16"
  enable_dns_hostnames = true
  enable_dns_support   = true
  tags = { Name = "upi-platform-${var.environment}-vpc" }
}

resource "aws_subnet" "private_a" {
  vpc_id            = aws_vpc.main.id
  cidr_block        = "10.20.10.0/24"
  availability_zone = "${var.aws_region}a"
  tags = { Name = "upi-private-a" }
}

resource "aws_subnet" "private_b" {
  vpc_id            = aws_vpc.main.id
  cidr_block        = "10.20.11.0/24"
  availability_zone = "${var.aws_region}b"
  tags = { Name = "upi-private-b" }
}

resource "aws_db_subnet_group" "postgres" {
  name       = "upi-postgres-subnets-${var.environment}"
  subnet_ids = [aws_subnet.private_a.id, aws_subnet.private_b.id]
}

resource "aws_security_group" "rds_sg" {
  name        = "upi-rds-sg-${var.environment}"
  description = "Allow PostgreSQL traffic only from private application subnets"
  vpc_id      = aws_vpc.main.id

  ingress {
    from_port   = 5432
    to_port     = 5432
    protocol    = "tcp"
    cidr_blocks = ["10.20.0.0/16"]
  }
}

resource "aws_db_instance" "postgres" {
  identifier              = "upi-platform-${var.environment}-db"
  engine                  = "postgres"
  engine_version          = "16.4"
  instance_class          = "db.t4g.medium"
  allocated_storage       = 50
  max_allocated_storage   = 200
  storage_encrypted       = true
  db_name                 = "upipay"
  username                = var.db_master_username
  password                = var.db_master_password
  db_subnet_group_name    = aws_db_subnet_group.postgres.name
  vpc_security_group_ids  = [aws_security_group.rds_sg.id]
  multi_az                = true
  publicly_accessible     = false
  backup_retention_period = 30
  deletion_protection     = true
  skip_final_snapshot     = false
}

resource "aws_secretsmanager_secret" "app_secrets" {
  name                    = "upi-platform/${var.environment}/app-secrets"
  recovery_window_in_days = 30
}

resource "aws_ecs_cluster" "main" {
  name = "upi-platform-${var.environment}"
  setting {
    name  = "containerInsights"
    value = "enabled"
  }
}

output "rds_endpoint" {
  value = aws_db_instance.postgres.endpoint
}

output "secrets_manager_arn" {
  value = aws_secretsmanager_secret.app_secrets.arn
}
