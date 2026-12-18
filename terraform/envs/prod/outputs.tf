# apply の最後に表示される値。
# deploy.yml がこの app_url を読み取り、E2E テストと Actions の画面表示に使う。
output "app_url" {
  value = module.alb.url
}

output "azs" {
  value = module.network.azs
}

output "ecs_cluster" {
  value = module.app.cluster_name
}
