# =============================================================================
# prod 環境：使う時だけ apply／使わない時は destroy する「アプリ層」
#   bootstrap で作った ECR・DynamoDB・IAMロールは名前で参照する（壊さない）
#   新しい環境を作るときは、このフォルダをコピーして env を変えるだけ
# =============================================================================

# Terraform 自体の設定（bootstrap と同じ）と、台帳（tfstate）の置き場所。
terraform {
  required_version = ">= 1.10, < 2.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }

  # backend ＝ 台帳の置き場所。bootstrap で作った S3 に置く。
  #   key          ＝ ロッカーの中のファイル名
  #   encrypt      ＝ 暗号化して保存
  #   use_lockfile ＝ 実行中は鍵をかけ、2つの作業が同時に台帳を書き換えないようにする
  # bucket は init 時に -backend-config="bucket=..." で渡す
  backend "s3" {
    key          = "prod/terraform.tfstate"
    region       = "ap-northeast-1"
    encrypt      = true
    use_lockfile = true
  }
}

# 操作する相手（AWS 東京リージョン）。作るものすべてに名札（タグ）を自動で付ける。
provider "aws" {
  region = var.region
  default_tags {
    tags = {
      Project     = var.project
      Environment = local.env
      ManagedBy   = "terraform"
    }
  }
}

# 名前の部品。name は aws-calc-prod になり、作るもの全部の名前の先頭に付く。
locals {
  env  = "prod"
  name = "${var.project}-${local.env}"
}

# --- bootstrap 層のリソースを参照 -------------------------------------------
# data ＝ 作らずに「名前で探して」情報（URL や ARN ＝ AWS 上の住所）を取ってくる。
# bootstrap で作った物を、ここから使うためのつなぎ役。prod を destroy しても、これらは消えない。
data "aws_ecr_repository" "app" {
  name = var.project
}

data "aws_dynamodb_table" "history" {
  name = "${var.project}-${local.env}-history"
}

data "aws_iam_role" "ecs_execution" {
  name = "${var.project}-ecs-execution"
}

data "aws_iam_role" "ecs_task" {
  name = "${var.project}-ecs-task"
}

# --- アプリ層 -----------------------------------------------------------------
# modules/ の部品を呼び出して組み立てる。= の右側が、部品に渡す値。
# module.network.vpc_id のように、前の部品の出力を次の部品に渡してつないでいる。

# 敷地（VPC）と区画（サブネット）を2つの AZ に作る。
module "network" {
  source   = "../../modules/network"
  name     = local.name
  az_count = 2
}

# 受付係（ALB）。証明書の ARN を渡すと HTTPS になる（未指定なら HTTP のみ）。
module "alb" {
  source          = "../../modules/alb"
  name            = local.name
  vpc_id          = module.network.vpc_id
  subnet_ids      = module.network.public_subnet_ids
  certificate_arn = var.certificate_arn
}

# コンテナを動かす厨房（ECS Fargate）。
module "app" {
  source                = "../../modules/ecs_service"
  name                  = local.name
  region                = var.region
  vpc_id                = module.network.vpc_id
  subnet_ids            = module.network.public_subnet_ids
  alb_security_group_id = module.alb.security_group_id
  target_group_arn      = module.alb.target_group_arn
  # どのイメージを動かすか。タグ（: の後ろ）には GitHub のコミットID が入る。
  image              = "${data.aws_ecr_repository.app.repository_url}:${var.image_tag}"
  execution_role_arn = data.aws_iam_role.ecs_execution.arn
  task_role_arn      = data.aws_iam_role.ecs_task.arn
  log_group_name     = "/ecs/${local.name}" # bootstrap で作成済み
  desired_count      = var.desired_count
  use_spot           = var.use_spot

  # コンテナに渡す環境変数。app/repository.py がこれを見て、DynamoDB に保存する。
  environment = {
    HISTORY_BACKEND    = "dynamodb"
    HISTORY_TABLE_NAME = data.aws_dynamodb_table.history.name
    AWS_REGION         = var.region
    APP_VERSION        = var.image_tag
  }

  # ALBのリスナーができてからサービスを作る（順序を守らないと作成エラーになる）
  depends_on = [module.alb]
}
