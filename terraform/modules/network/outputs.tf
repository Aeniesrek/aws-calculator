# この部品の出力（関数でいう戻り値）。alb と ecs_service に渡される。

output "vpc_id" {
  value = aws_vpc.this.id
}

# [*] ＝ 全部の区画の id をリストにして返す。
output "public_subnet_ids" {
  value = aws_subnet.public[*].id
}

output "azs" {
  value = local.azs
}
