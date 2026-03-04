terraform {
  required_version = ">=1.0"
  required_providers {
    archive = {
      source = "hashicorp/archive"
      version = "~> 2.7.0"
      }
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.34.0"
    }
  }
}

provider "aws" {
  region  = var.aws_region
  profile = var.aws_profile
 }

