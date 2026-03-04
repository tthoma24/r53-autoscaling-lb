variable "hosted_zone_id" {
  description = "The ID of the Route 53 hosted zone"
  type        = string
}

variable "asg_name_to_dns" {
  description = "Mapping of AutoScaling group names to DNS records"
  type        = map(string)
}