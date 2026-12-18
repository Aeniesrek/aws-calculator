# ECS Fargate クラスタ＋サービス。
# タスクは複数AZに自動で分散配置され、ALB配下でヘルスチェックされる。
# on_demand_base_count 台は通常のFargate、残りは Fargate Spot（最大約70%引き）。

# 業務日誌（CloudWatch Logs）。retention_in_days 日たったログは自動で消える。
# ※注意: この部品は prod と一緒に毎晩消えるため、日誌も毎晩消えてしまう。
resource "aws_cloudwatch_log_group" "app" {
  name              = "/ecs/${var.name}"
  retention_in_days = var.log_retention_days
}

# ECS クラスタ ＝ コンテナを動かすお店の枠。Container Insights（詳しい監視）は有料なのでオフ。
resource "aws_ecs_cluster" "this" {
  name = var.name
  setting {
    name  = "containerInsights"
    value = "disabled" # 有料のため既定はOFF
  }
}

# このお店で使えるレンタル厨房の種類：通常の Fargate と、安い Fargate Spot。
resource "aws_ecs_cluster_capacity_providers" "this" {
  cluster_name       = aws_ecs_cluster.this.name
  capacity_providers = ["FARGATE", "FARGATE_SPOT"]
}

# コンテナの門番。
resource "aws_security_group" "task" {
  name        = "${var.name}-task"
  description = "ECS task: allow app port only from ALB"
  vpc_id      = var.vpc_id
}

# 受付係（ALB）の門番を通ってきた通信だけ、8000番で受け付ける。
# 世界中から直接コンテナに来る通信は、ここで全部はじかれる。
resource "aws_vpc_security_group_ingress_rule" "from_alb" {
  security_group_id            = aws_security_group.task.id
  referenced_security_group_id = var.alb_security_group_id
  ip_protocol                  = "tcp"
  from_port                    = var.container_port
  to_port                      = var.container_port
}

# 出ていく通信はすべて許可（ECR からイメージを取る、DynamoDB に書く、など）。
resource "aws_vpc_security_group_egress_rule" "all" {
  security_group_id = aws_security_group.task.id
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "-1"
}

# タスク定義 ＝ コンテナの設計図。
#   cpu = 256 ＝ 0.25 vCPU、memory = 512 ＝ 0.5 GB
#   execution_role ＝ ECS が準備に使う社員証（イメージの取得・日誌の書き込み）
#   task_role      ＝ アプリ自身が使う社員証（DynamoDB へのアクセス）
resource "aws_ecs_task_definition" "app" {
  family                   = var.name
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = var.cpu
  memory                   = var.memory
  execution_role_arn       = var.execution_role_arn
  task_role_arn            = var.task_role_arn

  # どの OS・CPU の種類で動かすか（Linux / x86_64）。
  runtime_platform {
    operating_system_family = "LINUX"
    cpu_architecture        = var.cpu_architecture
  }

  # コンテナの中身の設定。jsonencode ＝ Terraform の書き方を、ECS が読める JSON に変換する。
  container_definitions = jsonencode([{
    name         = "app"
    image        = var.image
    essential    = true
    portMappings = [{ containerPort = var.container_port, protocol = "tcp" }]
    # Terraform の map {名前 = 値} を、ECS が求める [{name, value}, ...] の形に並べ替える。
    environment = [for k, v in var.environment : { name = k, value = v }]
    # コンテナのログ（print や logger の出力）を、CloudWatch Logs に送る設定。
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        awslogs-group         = aws_cloudwatch_log_group.app.name
        awslogs-region        = var.region
        awslogs-stream-prefix = "app"
      }
    }
  }])
}

# ECS サービス ＝ 店長。desired_count 台のコンテナを常に動かし続け、倒れたら新しく起動する。
#   health_check_grace_period_seconds ＝ 起動直後の30秒は、ヘルスチェックの失敗を大目に見る
#   wait_for_steady_state ＝ 新しいコンテナが安定して動くまで、apply を終わらせずに待つ
resource "aws_ecs_service" "app" {
  name                              = "app"
  cluster                           = aws_ecs_cluster.this.id
  task_definition                   = aws_ecs_task_definition.app.arn
  desired_count                     = var.desired_count
  health_check_grace_period_seconds = 30
  wait_for_steady_state             = true # 新バージョンが安定するまで apply を待つ（E2Eテストの前提）

  # どのレンタル厨房を何台使うか。
  #   base   ＝ 最低この台数は、通常の Fargate で動かす（1台）
  #   weight ＝ base を超えた分の配分。Spot を使う場合は 通常 0 : Spot 1 ＝ 残りは全部 Spot
  # → 2台なら「通常1台 + Spot 1台」になる。Spot が回収されても、通常の1台は残る。
  capacity_provider_strategy {
    capacity_provider = "FARGATE"
    base              = var.on_demand_base_count
    weight            = var.use_spot ? 0 : 1
  }

  dynamic "capacity_provider_strategy" {
    for_each = var.use_spot ? [1] : []
    content {
      capacity_provider = "FARGATE_SPOT"
      weight            = 1
    }
  }

  # どの区画（サブネット）に、どの門番を付けて置くか。
  network_configuration {
    subnets          = var.subnet_ids
    security_groups  = [aws_security_group.task.id]
    assign_public_ip = true # NAT Gateway を使わずにECR等へ接続するため
  }

  # 受付係の窓口リストに、このコンテナ（app の 8000番）を登録する。
  load_balancer {
    target_group_arn = var.target_group_arn
    container_name   = "app"
    container_port   = var.container_port
  }

  # 新バージョンが起動に失敗したら自動で元に戻す
  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }

  # depends_on ＝ 参照関係がなくても「これを先に作ってから」と順番を指定する書き方。
  depends_on = [aws_ecs_cluster_capacity_providers.this]
}
