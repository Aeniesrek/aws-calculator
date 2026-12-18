output "app_url" {
  value = module.alb.url
}

output "azs" {
  value = module.network.azs
}

output "ecs_cluster" {
  value = module.app.cluster_name
}
