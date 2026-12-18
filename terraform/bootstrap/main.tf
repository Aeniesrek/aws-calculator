# =============================================================================
# bootstrap：最初に1回だけ手元PCから実行する「土台」
#   - 壊さない（destroyしない）リソースだけを置く
#   - Terraform状態保存用S3 / ECR / DynamoDB(履歴データ) / IAMロール / 予算アラート
#   - 状態ファイルはローカル（terraform.tfstate）に保存される
# =============================================================================

# Terraform 自体の設定。使ってよい Terraform のバージョンと、AWS 用の部品（プロバイダ）を指定する。
#   "~> 6.0" ＝ 6.x の範囲なら OK（勝手に 7.0 にはしない）
terraform {
  required_version = ">= 1.10"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

# 操作する相手（AWS）と場所（リージョン ＝ 東京）。
# default_tags ＝ ここで作るすべてのものに自動で付く名札。後から「どのプロジェクトの物か」が分かる。
provider "aws" {
  region = var.region
  default_tags {
    tags = {
      Project   = var.project
      ManagedBy = "terraform"
      Layer     = "bootstrap"
    }
  }
}

# 今ログインしている AWS アカウントの情報を調べる（作るのではなく、参照するだけ）。
data "aws_caller_identity" "current" {}

# アカウントID（12桁の番号）を短い名前で使えるようにする。S3 バケット名を世界で1つにするのに使う。
locals {
  account_id = data.aws_caller_identity.current.account_id
}

# -----------------------------------------------------------------------------
# Terraform 状態ファイル保存用 S3（ロックは S3 ネイティブロック use_lockfile を使用）
# -----------------------------------------------------------------------------
# ロッカー（バケット）本体。名前は世界中で重複できないので、末尾にアカウントIDを付ける。
resource "aws_s3_bucket" "tfstate" {
  bucket = "${var.project}-tfstate-${local.account_id}"
}

# バージョニング：上書きしても古い版を残す。台帳が壊れても、前の版に戻せる。
resource "aws_s3_bucket_versioning" "tfstate" {
  bucket = aws_s3_bucket.tfstate.id
  versioning_configuration {
    status = "Enabled"
  }
}

# 暗号化：保存するファイルを自動で暗号化する。
resource "aws_s3_bucket_server_side_encryption_configuration" "tfstate" {
  bucket = aws_s3_bucket.tfstate.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

# 公開ブロック：うっかりインターネットに公開してしまう設定を、すべて禁止する。
resource "aws_s3_bucket_public_access_block" "tfstate" {
  bucket                  = aws_s3_bucket.tfstate.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# -----------------------------------------------------------------------------
# ECR（Dockerイメージ置き場）
# -----------------------------------------------------------------------------
# name ＝ 倉庫の名前。
# image_tag_mutability ＝ 同じタグ名でイメージを上書きしてよいか（MUTABLE ＝ してよい）。
resource "aws_ecr_repository" "app" {
  name                 = var.project
  image_tag_mutability = "MUTABLE"

  image_scanning_configuration {
    scan_on_push = true # 脆弱性の基本スキャン（無料）
  }
}

# 古いイメージを自動で消すお掃除ルール。
resource "aws_ecr_lifecycle_policy" "app" {
  repository = aws_ecr_repository.app.name
  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "最新10個だけ残す（保管料の節約）"
      selection = {
        tagStatus   = "any"
        countType   = "imageCountMoreThan"
        countNumber = 10
      }
      action = { type = "expire" }
    }]
  })
}

# -----------------------------------------------------------------------------
# DynamoDB（計算履歴）— 環境ごとに1テーブル。アプリをdestroyしてもデータは残る
# -----------------------------------------------------------------------------
# for_each ＝ environments の数だけテーブルを作る（今は prod の1つだけ）。
# each.key に環境名が入る → テーブル名は aws-calc-prod-history になる。
resource "aws_dynamodb_table" "history" {
  for_each = toset(var.environments)

  name         = "${var.project}-${each.key}-history"
  billing_mode = "PAY_PER_REQUEST" # 使った分だけ課金
  # キー：pk（どの冊に書くか）と sk（冊の中での並び順）。詳しくは app/repository.py を参照。
  hash_key  = "pk"
  range_key = "sk"
  # 削除保護：Terraform や管理画面から、誤って消せないようにする。
  deletion_protection_enabled = true

  # キーに使う項目の型を宣言する（S ＝ 文字列）。キー以外の項目は事前の宣言がいらない。
  attribute {
    name = "pk"
    type = "S"
  }
  attribute {
    name = "sk"
    type = "S"
  }
}

# -----------------------------------------------------------------------------
# ECS タスク用 IAM ロール
#   execution role = ECSがイメージ取得・ログ出力に使う
#   task role      = アプリ自身がDynamoDBへアクセスするのに使う
# -----------------------------------------------------------------------------
# 「この社員証は ECS のコンテナだけが使える」という条件（信頼ポリシー）。
# この data は AWS に何かを作るのではなく、権限の文書（JSON）を組み立てるだけ。
data "aws_iam_policy_document" "ecs_tasks_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ecs-tasks.amazonaws.com"]
    }
  }
}

# ECS が準備に使う社員証。
resource "aws_iam_role" "ecs_execution" {
  name               = "${var.project}-ecs-execution"
  assume_role_policy = data.aws_iam_policy_document.ecs_tasks_assume.json
}

# AWS が用意している定番の権限（ECR からイメージを取る・日誌を書く）を付ける。
resource "aws_iam_role_policy_attachment" "ecs_execution" {
  role       = aws_iam_role.ecs_execution.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

# アプリ自身が使う社員証。
resource "aws_iam_role" "ecs_task" {
  name               = "${var.project}-ecs-task"
  assume_role_policy = data.aws_iam_policy_document.ecs_tasks_assume.json
}

# アプリに許可する操作は「書く・読む・テーブル情報を見る」の3つだけ（最小権限）。
# 削除（DeleteItem）などは許可していない。
resource "aws_iam_role_policy" "ecs_task_dynamodb" {
  name = "dynamodb-history"
  role = aws_iam_role.ecs_task.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["dynamodb:PutItem", "dynamodb:Query", "dynamodb:DescribeTable"]
      Resource = [for t in aws_dynamodb_table.history : t.arn]
    }]
  })
}

# -----------------------------------------------------------------------------
# GitHub Actions → AWS の認証（OIDC：長期アクセスキーを使わない方式）
# -----------------------------------------------------------------------------
# 「GitHub が発行した入館証を信用する」という登録。
# これにより、AWS のパスワード（アクセスキー）を GitHub に預けずに済む。
resource "aws_iam_openid_connect_provider" "github" {
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
}

# GitHub 用の社員証を使える条件。
#   aud ＝ 入館証の宛先が AWS であること
#   sub ＝ 指定したリポジトリの main ブランチから動いていること（他のリポジトリやブランチは不可）
data "aws_iam_policy_document" "github_assume" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]
    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.github.arn]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }
    # mainブランチからの実行だけ許可。
    # GitHubの新形式(immutable subject: owner@ID/repo@ID)と旧形式の両方を受け付ける（どちらも同じrepo/mainのみ）
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values = compact([
        "repo:${var.github_repo}:ref:refs/heads/main",
        var.github_repo_immutable == "" ? "" : "repo:${var.github_repo_immutable}:ref:refs/heads/main",
      ])
    }
  }
}

# GitHub Actions 用の社員証。max_session_duration ＝ 1回の有効時間（3600秒 ＝ 1時間）。
resource "aws_iam_role" "github_deploy" {
  name                 = "${var.project}-github-deploy"
  assume_role_policy   = data.aws_iam_policy_document.github_assume.json
  max_session_duration = 3600
}

# IAM以外の操作（VPC/ALB/ECS/ECR/S3…）を許可。IAMロールの作成権限は持たせない
# ※注意: PowerUserAccess はかなり広い権限（IAM 以外のほぼ何でもできる）。
#   本格的に運用するなら、必要な操作だけに絞った専用の権限にするのが望ましい。
resource "aws_iam_role_policy_attachment" "github_poweruser" {
  role       = aws_iam_role.github_deploy.name
  policy_arn = "arn:aws:iam::aws:policy/PowerUserAccess"
}

# PassRole ＝「コンテナにこの社員証を持たせてよい」という許可。
# GitHub は社員証を作ることはできず、bootstrap で作った2枚を渡すことだけできる。
resource "aws_iam_role_policy" "github_iam_limited" {
  name = "pass-ecs-roles"
  role = aws_iam_role.github_deploy.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["iam:PassRole", "iam:GetRole"]
      Resource = [aws_iam_role.ecs_execution.arn, aws_iam_role.ecs_task.arn]
    }]
  })
}

# -----------------------------------------------------------------------------
# 予算アラート（使いすぎ防止）
# -----------------------------------------------------------------------------
# 月の料金が、予算の 80% を超えたとき（実績）と、100% を超えそうなとき（予測）にメールが届く。
# ※ 通知するだけで、課金を止めるわけではない。
resource "aws_budgets_budget" "monthly" {
  name         = "${var.project}-monthly"
  budget_type  = "COST"
  limit_amount = tostring(var.budget_limit_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 80
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [var.budget_email]
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 100
    threshold_type             = "PERCENTAGE"
    notification_type          = "FORECASTED"
    subscriber_email_addresses = [var.budget_email]
  }
}
