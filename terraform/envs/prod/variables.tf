# prod 環境への入力。GitHub Actions は image_tag だけを -var で渡し、残りは default を使う。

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

# 常に動かしておくコンテナの台数。
variable "desired_count" {
  type    = number
  default = 2
}

# Fargate Spot（余り物セール）を使うか。true なら1台は通常価格、残りは Spot。
variable "use_spot" {
  type    = bool
  default = true
}

# null ＝「値なし」。証明書を指定しなければ HTTP のみで動く。
variable "certificate_arn" {
  description = "独自ドメインでHTTPSにする場合のACM証明書ARN"
  type        = string
  default     = null
}
