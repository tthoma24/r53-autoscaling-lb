variable "hosted_zone_id" {
  description = "The ID of the Route 53 hosted zone"
  type        = string
}

variable "asg_name_to_dns" {
  description = "Mapping of AutoScaling group names to DNS records"
  type        = map(string)
}

variable "aws_profile" {
  description = "Use credentials from specified .aws/credentials profile"
  type	      = string
  default     = ""
}

variable "aws_region" {
  description = "AWS Region identifier"
  type = string
  default = ""
}
