variable "name" {
  type = string
}

variable "cidr_block" {
  type    = string
  default = "10.0.0.0/16"
}

variable "az_count" {
  description = "使うAZの数（マルチAZにするため2以上）"
  type        = number
  default     = 2
  validation {
    condition     = var.az_count >= 2
    error_message = "マルチAZ構成のため az_count は2以上にしてください。"
  }
}
