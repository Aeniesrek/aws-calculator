# インターネット向け ALB。certificate_arn を渡すと HTTPS(443) を有効にし、
# HTTP(80) は HTTPS へリダイレクトする。未指定なら HTTP のみ。

# 証明書が渡されたかどうか（null ＝ 渡されていない）。以降、これを見て HTTPS 用の物を作るか決める。
locals {
  https_enabled = var.certificate_arn != null
}

# 受付係の門番（セキュリティグループ）。中身は下の ingress / egress ルールで決める。
resource "aws_security_group" "alb" {
  name        = "${var.name}-alb"
  description = "ALB: allow HTTP/HTTPS from internet"
  vpc_id      = var.vpc_id
}

# 入ってくる通信（ingress）：0.0.0.0/0（＝ 世界中）から、80番（HTTP）は通す。
resource "aws_vpc_security_group_ingress_rule" "http" {
  security_group_id = aws_security_group.alb.id
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "tcp"
  from_port         = 80
  to_port           = 80
}

# 443番（HTTPS）は、証明書があるときだけ通す。
# count = 0 なら作らない、1 なら1つ作る（条件付きで作るときの定番の書き方）。
resource "aws_vpc_security_group_ingress_rule" "https" {
  count             = local.https_enabled ? 1 : 0
  security_group_id = aws_security_group.alb.id
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
}

# 出ていく通信（egress）：すべて許可（コンテナへ転送するため）。ip_protocol = "-1" ＝ 全種類。
resource "aws_vpc_security_group_egress_rule" "all" {
  security_group_id = aws_security_group.alb.id
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "-1"
}

# 受付係（ALB）本体。internal = false ＝ インターネット向け。2つの区画にまたがって立つ。
resource "aws_lb" "this" {
  name               = var.name
  load_balancer_type = "application"
  internal           = false
  security_groups    = [aws_security_group.alb.id]
  subnets            = var.subnet_ids
}

# 案内先の窓口リスト（ターゲットグループ）。ECS がコンテナを起動するたびに、ここへ自動で登録する。
#   target_type = "ip"     ＝ 窓口を IP アドレスで指定する（Fargate はこの方式）
#   deregistration_delay  ＝ 窓口を閉じるとき、対応中のお客さんを最大30秒待ってから閉じる
resource "aws_lb_target_group" "app" {
  name                 = "${var.name}-app"
  port                 = var.target_port
  protocol             = "HTTP"
  target_type          = "ip" # Fargate は ip ターゲット
  vpc_id               = var.vpc_id
  deregistration_delay = 30

  # 15秒ごとに /health へ「元気？」と聞く。2回続けて 200 が返れば元気、3回続けて失敗したら不調と判断。
  health_check {
    path                = var.health_check_path
    matcher             = "200"
    interval            = 15
    timeout             = 5
    healthy_threshold   = 2
    unhealthy_threshold = 3
  }
}

# 80番（HTTP）の受付ルール。dynamic ＝ 条件によって中身を切り替える書き方。
#   証明書なし → そのまま窓口へ転送する（forward）
#   証明書あり → HTTPS へ案内し直す（redirect。301 ＝ 恒久的に移動した、という意味）
resource "aws_lb_listener" "http" {
  load_balancer_arn = aws_lb.this.arn
  port              = 80
  protocol          = "HTTP"

  dynamic "default_action" {
    for_each = local.https_enabled ? [] : [1]
    content {
      type             = "forward"
      target_group_arn = aws_lb_target_group.app.arn
    }
  }

  dynamic "default_action" {
    for_each = local.https_enabled ? [1] : []
    content {
      type = "redirect"
      redirect {
        port        = "443"
        protocol    = "HTTPS"
        status_code = "HTTP_301"
      }
    }
  }
}

# 443番（HTTPS）の受付ルール。証明書があるときだけ作る。
# ssl_policy ＝ 使ってよい暗号の種類（TLS 1.2 以上の安全なものだけ）。
resource "aws_lb_listener" "https" {
  count             = local.https_enabled ? 1 : 0
  load_balancer_arn = aws_lb.this.arn
  port              = 443
  protocol          = "HTTPS"
  ssl_policy        = "ELBSecurityPolicy-TLS13-1-2-2021-06"
  certificate_arn   = var.certificate_arn

  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.app.arn
  }
}
