# 入力（変数）の定義。値は terraform.tfvars に書く。書かなければ default（初期値）が使われる。
# default がないもの（github_repo, budget_email）は、必ず指定が必要。

variable "project" {
  description = "リソース名の接頭辞"
  type        = string
  default     = "aws-calc"
}

# AWS のリージョン。ap-northeast-1 ＝ 東京。
variable "region" {
  type    = string
  default = "ap-northeast-1"
}

variable "github_repo" {
  description = "GitHubリポジトリ（例: yourname/aws-calculator）"
  type        = string
}

variable "github_repo_immutable" {
  description = <<-EOT
    GitHubのimmutable subject形式のリポジトリ識別子（例: yourname@12345678/aws-calculator@987654321）。
    確認: gh api repos/OWNER/REPO/actions/oidc/customization/sub の sub_claim_prefix から "repo:" を除いた値。
    空なら旧形式のみ許可。
  EOT
  type        = string
  default     = ""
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

variable "log_retention_days" {
  description = "業務日誌（CloudWatch Logs）を残す日数"
  type        = number
  default     = 14
}

variable "terraform_version" {
  description = "夜間 destroy で使う Terraform のバージョン（GitHub Actions と合わせる）"
  type        = string
  default     = "1.17.3"
}

variable "nightly_destroy_schedule" {
  description = "夜間 destroy の時刻（日本時間）。cron(分 時 日 月 曜日 年)"
  type        = string
  default     = "cron(0 0 * * ? *)" # 毎日 0:00
}

variable "nightly_destroy_enabled" {
  description = "夜間 destroy を動かすか（一時的に止めたいときは false）"
  type        = bool
  default     = true
}
