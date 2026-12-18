variable "project" {
  type    = string
  default = "aws-calc"
}

variable "region" {
  type    = string
  default = "ap-northeast-1"
}

variable "image_tag" {
  description = "デプロイするイメージのタグ（GitHub Actions がコミットSHAを渡す）"
  type        = string
}

variable "desired_count" {
  type    = number
  default = 2
}

variable "use_spot" {
  type    = bool
  default = true
}

variable "certificate_arn" {
  description = "独自ドメインでHTTPSにする場合のACM証明書ARN"
  type        = string
  default     = null
}
