# =============================================================================
# prod 環境：使う時だけ apply／使わない時は destroy する「アプリ層」
#   bootstrap で作った ECR・DynamoDB・IAMロールは名前で参照する（壊さない）
#   新しい環境を作るときは、このフォルダをコピーして env を変えるだけ
# =============================================================================

terraform {
  required_version = ">= 1.10"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }

  # bucket は init 時に -backend-config="bucket=..." で渡す
  backend "s3" {
    key          = "prod/terraform.tfstate"
    region       = "ap-northeast-1"
    encrypt      = true
    use_lockfile = true
  }
}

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

locals {
  env  = "prod"
  name = "${var.project}-${local.env}"
}

# --- bootstrap 層のリソースを参照 -------------------------------------------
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
module "network" {
  source   = "../../modules/network"
  name     = local.name
  az_count = 2
}

module "alb" {
  source          = "../../modules/alb"
  name            = local.name
  vpc_id          = module.network.vpc_id
  subnet_ids      = module.network.public_subnet_ids
  certificate_arn = var.certificate_arn
}

module "app" {
  source                = "../../modules/ecs_service"
  name                  = local.name
  region                = var.region
  vpc_id                = module.network.vpc_id
  subnet_ids            = module.network.public_subnet_ids
  alb_security_group_id = module.alb.security_group_id
  target_group_arn      = module.alb.target_group_arn
  image                 = "${data.aws_ecr_repository.app.repository_url}:${var.image_tag}"
  execution_role_arn    = data.aws_iam_role.ecs_execution.arn
  task_role_arn         = data.aws_iam_role.ecs_task.arn
  desired_count         = var.desired_count
  use_spot              = var.use_spot

  environment = {
    HISTORY_BACKEND    = "dynamodb"
    HISTORY_TABLE_NAME = data.aws_dynamodb_table.history.name
    AWS_REGION         = var.region
    APP_VERSION        = var.image_tag
  }

  # ALBのリスナーができてからサービスを作る（順序を守らないと作成エラーになる）
  depends_on = [module.alb]
}
