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

# 今動いているイメージのタグ。deploy.yml が「1つ前のバージョン」を覚えておき、
# E2E テストに失敗したとき、そのバージョンに戻す（ロールバック）のに使う。
output "image_tag" {
  value = var.image_tag
}
