variable "project" {
  description = "リソース名の接頭辞"
  type        = string
  default     = "aws-calc"
}

variable "region" {
  type    = string
  default = "ap-northeast-1"
}

variable "github_repo" {
  description = "GitHubリポジトリ（例: yourname/aws-calculator）"
  type        = string
}

variable "environments" {
  description = "環境名の一覧。dev/staging を足すとテーブルも増える"
  type        = list(string)
  default     = ["prod"]
}

variable "budget_limit_usd" {
  description = "月の予算上限（USD）。80%超過・100%超過見込みでメール通知"
  type        = number
  default     = 10
}

variable "budget_email" {
  description = "予算アラートの通知先メールアドレス"
  type        = string
}
