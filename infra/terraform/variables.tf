variable "region" {
  type    = string
  default = "eu-west-2"
}

variable "environment" {
  type = string
  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "environment must be dev, staging or prod"
  }
}

variable "vpc_id" { type = string }

variable "private_subnet_ids" {
  type = list(string)
  validation {
    condition     = length(var.private_subnet_ids) >= 2
    error_message = "two private subnets are needed for a multi-AZ broker and service"
  }
}

variable "image_tag" { type = string }

variable "desired_count" {
  type    = number
  default = 2
}

variable "broker_instance_type" {
  type    = string
  default = "mq.m5.large"
}

variable "broker_password" {
  type      = string
  sensitive = true
}

variable "rabbitmq_url_secret_arn" {
  type        = string
  description = "Secrets Manager ARN holding the amqps:// URL the service publishes to"
}
