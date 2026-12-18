# VPC と、複数AZにまたがるパブリックサブネット。
# コスト優先のため NAT Gateway は作らない（タスクはパブリックサブネットに置き、
# セキュリティグループで ALB からの通信だけ受け付ける）。
# 将来プライベートサブネット＋NATが必要になったら、このモジュールに追加する。

# この地域（東京）で今使える AZ（データセンター）の一覧を調べる。
data "aws_availability_zones" "available" {
  state = "available"
}

# その中から先頭の az_count 個（2個）を使う。例: ["ap-northeast-1a", "ap-northeast-1c"]
# slice(リスト, 開始, 終了) ＝ リストの一部を切り出す関数。
locals {
  azs = slice(data.aws_availability_zones.available.names, 0, var.az_count)
}

# 敷地（VPC）。
# enable_dns_* ＝ 敷地の中で、名前（ドメイン名）を使って通信できるようにする。
resource "aws_vpc" "this" {
  cidr_block           = var.cidr_block
  enable_dns_support   = true
  enable_dns_hostnames = true
  tags                 = { Name = var.name }
}

# 正門（インターネットゲートウェイ）。これがないと、敷地の外と通信できない。
resource "aws_internet_gateway" "this" {
  vpc_id = aws_vpc.this.id
  tags   = { Name = var.name }
}

# 区画（サブネット）を AZ の数だけ作る。count.index には 0, 1 が順に入る。
# cidrsubnet(...) ＝ 敷地の住所を区切る計算。10.0.0.0/24 と 10.0.1.0/24（それぞれ256個の住所）になる。
# map_public_ip_on_launch = false ＝ 自動では公開IPを付けない（必要なものだけ個別に付ける）。
resource "aws_subnet" "public" {
  count                   = var.az_count
  vpc_id                  = aws_vpc.this.id
  availability_zone       = local.azs[count.index]
  cidr_block              = cidrsubnet(var.cidr_block, 8, count.index)
  map_public_ip_on_launch = false
  tags                    = { Name = "${var.name}-public-${local.azs[count.index]}" }
}

# 道案内の看板。0.0.0.0/0（＝ 宛先がどこでも）は正門へ向かう。
resource "aws_route_table" "public" {
  vpc_id = aws_vpc.this.id
  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.this.id
  }
  tags = { Name = "${var.name}-public" }
}

# 看板を各区画に掲げる（区画と道案内を結びつける）。
resource "aws_route_table_association" "public" {
  count          = var.az_count
  subnet_id      = aws_subnet.public[count.index].id
  route_table_id = aws_route_table.public.id
}
