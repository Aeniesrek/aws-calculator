# =============================================================================
# bootstrap：最初に1回だけ手元PCから実行する「土台」
#   - 壊さない（destroyしない）リソースだけを置く
#   - Terraform状態保存用S3 / ECR / DynamoDB(履歴データ) / ログ / IAMロール / 予算アラート
#   - 状態ファイルは、ここで作る S3 に保存する（初回だけ手元に作り、あとで S3 へ移す。README 参照）
# =============================================================================

# Terraform 自体の設定。使ってよい Terraform のバージョンと、AWS 用の部品（プロバイダ）を指定する。
#   "~> 6.0" ＝ 6.x の範囲なら OK（勝手に 7.0 にはしない）
terraform {
  required_version = ">= 1.10, < 2.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }

  # 台帳の置き場所。prod と同じ S3 の、別のファイル（bootstrap/）に置く。
  # bucket は init 時に -backend-config="bucket=..." で渡す。
  # ※ 一番最初はこの S3 がまだ無いので、この backend ブロックを一時的に外して作る（README 参照）。
  backend "s3" {
    key          = "bootstrap/terraform.tfstate"
    region       = "ap-northeast-1"
    encrypt      = true
    use_lockfile = true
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
# image_tag_mutability ＝ 同じタグ名でイメージを上書きしてよいか。
#   IMMUTABLE ＝ 上書き禁止。タグ（コミットID）と中身の対応が、後から変わらないことを保証する。
resource "aws_ecr_repository" "app" {
  name                 = var.project
  image_tag_mutability = "IMMUTABLE"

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

  # TTL（自動削除）：expires_at の時刻を過ぎた履歴を、DynamoDB が自動で消す（無料）。
  # アプリは書き込むときに「30日後」を入れている（app/repository.py）。
  ttl {
    attribute_name = "expires_at"
    enabled        = true
  }

  # PITR（ポイントインタイムリカバリ）：過去35日間の好きな時点に、データを巻き戻せるようにする。
  point_in_time_recovery {
    enabled = true
  }
}

# -----------------------------------------------------------------------------
# CloudWatch Logs（業務日誌）— 環境ごとに1つ。
#   prod 層に置くと毎晩の destroy で日誌まで消えてしまうので、土台側に置く。
# -----------------------------------------------------------------------------
resource "aws_cloudwatch_log_group" "app" {
  for_each = toset(var.environments)

  name              = "/ecs/${var.project}-${each.key}"
  retention_in_days = var.log_retention_days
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

# GitHub の入館証に書かれる「どこから動いているか（sub）」の先頭部分。
# GitHubの新形式(immutable subject: owner@ID/repo@ID)と旧形式の両方を受け付ける（どちらも同じリポジトリ）。
locals {
  github_subjects = compact([
    "repo:${var.github_repo}",
    var.github_repo_immutable == "" ? "" : "repo:${var.github_repo_immutable}",
  ])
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
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = [for s in local.github_subjects : "${s}:ref:refs/heads/main"]
    }
  }
}

# GitHub Actions 用の社員証。max_session_duration ＝ 1回の有効時間（3600秒 ＝ 1時間）。
resource "aws_iam_role" "github_deploy" {
  name                 = "${var.project}-github-deploy"
  assume_role_policy   = data.aws_iam_policy_document.github_assume.json
  max_session_duration = 3600
}

# デプロイ用の社員証に許可する操作（最小権限）。
#   「この電卓アプリを建てる・壊す」のに必要な操作だけを並べる。
#   以前は PowerUserAccess（IAM 以外ほぼ何でもできる）だったが、
#   万一 GitHub 側が乗っ取られたときの被害を小さくするため、ここまで絞っている。
#   できないこと：S3 の他のファイルや bootstrap の台帳に触る、DynamoDB のデータを読む・消す、
#                 ECR の倉庫自体を消す、IAM の社員証を作る、東京以外のリージョンを使う、など。
data "aws_iam_policy_document" "github_deploy" {
  # ① お弁当箱（Docker イメージ）を倉庫（ECR）に置く
  statement {
    sid       = "EcrLogin"
    actions   = ["ecr:GetAuthorizationToken"]
    resources = ["*"]
  }
  statement {
    sid = "EcrPushToAppRepository"
    actions = [
      "ecr:BatchCheckLayerAvailability",
      "ecr:InitiateLayerUpload",
      "ecr:UploadLayerPart",
      "ecr:CompleteLayerUpload",
      "ecr:PutImage",
      "ecr:BatchGetImage",
      "ecr:GetDownloadUrlForLayer",
      "ecr:DescribeImages",
      "ecr:DescribeRepositories",
      "ecr:ListTagsForResource",
      "ecr:GetLifecyclePolicy",
      "ecr:GetRepositoryPolicy",
    ]
    resources = [aws_ecr_repository.app.arn]
  }

  # ② 台帳（S3）を読み書きする。各環境のフォルダ（prod/ など）だけ。bootstrap/ には触れない
  statement {
    sid       = "TfStateList"
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.tfstate.arn]
  }
  statement {
    sid       = "TfStateReadWrite"
    actions   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
    resources = [for env in var.environments : "${aws_s3_bucket.tfstate.arn}/${env}/*"]
  }

  # ③ 土台で作った物を参照する（設定を読むだけ。履歴データは読めない）
  statement {
    sid       = "DescribeHistoryTables"
    actions   = ["dynamodb:Describe*", "dynamodb:ListTagsOfResource"]
    resources = [for t in aws_dynamodb_table.history : t.arn]
  }
  # PassRole ＝「コンテナにこの社員証を持たせてよい」という許可。
  # GitHub は社員証を作ることはできず、bootstrap で作った2枚を渡すことだけできる。
  statement {
    sid       = "PassEcsRoles"
    actions   = ["iam:GetRole", "iam:ListRoleTags", "iam:PassRole"]
    resources = [aws_iam_role.ecs_execution.arn, aws_iam_role.ecs_task.arn]
  }
  # ECS と ALB が初めて使われるときに AWS が自動で作る「サービス用の社員証」だけは、作成を許可する。
  statement {
    sid       = "ServiceLinkedRolesForEcsAndElb"
    actions   = ["iam:CreateServiceLinkedRole"]
    resources = ["*"]
    condition {
      test     = "StringEquals"
      variable = "iam:AWSServiceName"
      values   = ["ecs.amazonaws.com", "elasticloadbalancing.amazonaws.com"]
    }
  }

  # ④ お店（VPC / ALB / ECS）を建てる・壊す。東京リージョンだけ。
  #   ec2:*Vpc* のような * は「その文字を含む操作すべて」という意味。
  statement {
    sid = "AppLayerInRegion"
    actions = [
      "ec2:Describe*",
      "ec2:*Vpc*",
      "ec2:*Subnet*",
      "ec2:*InternetGateway*",
      "ec2:*RouteTable*",
      "ec2:*Route",
      "ec2:*SecurityGroup*",
      "ec2:CreateTags",
      "ec2:DeleteTags",
      "ec2:DeleteNetworkInterface",
      "elasticloadbalancing:*",
      "ecs:*",
    ]
    resources = ["*"]
    condition {
      test     = "StringEquals"
      variable = "aws:RequestedRegion"
      values   = [var.region]
    }
  }
}

resource "aws_iam_role_policy" "github_deploy" {
  name   = "deploy-least-privilege"
  role   = aws_iam_role.github_deploy.id
  policy = data.aws_iam_policy_document.github_deploy.json
}

# -----------------------------------------------------------------------------
# PR 用の「見るだけ」社員証（terraform plan 用）
#   main への PR を作ると、CI が「マージしたら AWS で何が変わるか」を表示する。
#   変更はできず、履歴データや他のファイルの中身も読めない。
# -----------------------------------------------------------------------------
data "aws_iam_policy_document" "github_plan_assume" {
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
    # このリポジトリの Pull Request からの実行だけ許可（フォークからの PR には入館証が発行されない）。
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = [for s in local.github_subjects : "${s}:pull_request"]
    }
  }
}

resource "aws_iam_role" "github_plan" {
  name                 = "${var.project}-github-plan"
  assume_role_policy   = data.aws_iam_policy_document.github_plan_assume.json
  max_session_duration = 3600
}

# AWS が用意している「全部見るだけ」の権限を付ける。
resource "aws_iam_role_policy_attachment" "github_plan_readonly" {
  role       = aws_iam_role.github_plan.name
  policy_arn = "arn:aws:iam::aws:policy/ReadOnlyAccess"
}

# ただし「データの中身」は見せない（Deny は Allow より強い）。
#   - DynamoDB の履歴データ
#   - S3 のファイル（各環境の台帳だけは plan に必要なので例外）
data "aws_iam_policy_document" "github_plan_deny_data" {
  statement {
    sid       = "DenyReadingTableItems"
    effect    = "Deny"
    actions   = ["dynamodb:GetItem", "dynamodb:BatchGetItem", "dynamodb:Query", "dynamodb:Scan"]
    resources = ["*"]
  }
  statement {
    sid           = "DenyReadingObjectsExceptEnvState"
    effect        = "Deny"
    actions       = ["s3:GetObject*"]
    not_resources = [for env in var.environments : "${aws_s3_bucket.tfstate.arn}/${env}/*"]
  }
}

resource "aws_iam_role_policy" "github_plan_deny_data" {
  name   = "deny-data-reads"
  role   = aws_iam_role.github_plan.id
  policy = data.aws_iam_policy_document.github_plan_deny_data.json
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
