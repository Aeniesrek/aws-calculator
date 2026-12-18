# apply の最後に表示される値。terraform output でいつでも見られる。

output "tf_state_bucket" {
  description = "GitHubのRepository variable TF_STATE_BUCKET に設定する"
  value       = aws_s3_bucket.tfstate.bucket
}

output "github_deploy_role_arn" {
  description = "GitHubのRepository variable AWS_ROLE_ARN に設定する"
  value       = aws_iam_role.github_deploy.arn
}

output "ecr_repository_url" {
  value = aws_ecr_repository.app.repository_url
}

output "history_tables" {
  value = { for k, t in aws_dynamodb_table.history : k => t.name }
}
