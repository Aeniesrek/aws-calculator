variable "name" {
  type = string
}

variable "vpc_id" {
  type = string
}

variable "subnet_ids" {
  description = "ALBを置くサブネット（2AZ以上）"
  type        = list(string)
}

variable "target_port" {
  type    = number
  default = 8000
}

variable "health_check_path" {
  type    = string
  default = "/health"
}

variable "certificate_arn" {
  description = "ACM証明書のARN。指定するとHTTPSを有効化"
  type        = string
  default     = null
}
