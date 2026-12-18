# terraform/bootstrap/ — 最初に1回だけ作る「土台」

`envs/prod`（お店）を GitHub Actions で自動で建てるために、**先に用意しておく必要があるもの**を作ります。
ここで作るものは毎晩の destroy でも**消しません**。

## 作るもの

| リソース | たとえ | なぜ土台に置くのか |
|---|---|---|
| S3 バケット（tfstate 用） | 建築業者の台帳を入れるロッカー | prod の台帳の置き場所。prod より先に必要 |
| ECR リポジトリ | お弁当箱（Docker イメージ）の倉庫 | 毎晩消すと、過去のイメージが全部消える |
| DynamoDB テーブル | 履歴ノート | 毎晩消すと、計算履歴が全部消える |
| CloudWatch Logs のロググループ | 業務日誌 | 毎晩消すと、前の日の障害を調べられない |
| IAM ロール（ECS 用 ×2） | コンテナの社員証 | 権限の管理は人がやるべき（自動化ロボットには作らせない） |
| OIDC プロバイダ＋IAM ロール（GitHub デプロイ用） | GitHub Actions の入館証 | これがないと GitHub が AWS に入れない。権限は「電卓アプリを建てる・壊す」のに必要な操作だけ |
| IAM ロール（GitHub PR 用） | 見学者用の入館証 | PR で「マージしたら何が変わるか（plan）」を見るため。見るだけで変更はできない |
| 夜間 destroy（EventBridge Scheduler＋CodeBuild） | 毎晩0時の片付け係 | prod を毎晩確実に片付ける。GitHub の予約実行は遅れたり止まったりするため、AWS 側に置く |
| 失敗通知（SNS＋EventBridge ルール） | 片付け失敗の知らせ | 片付けに失敗したら、予算アラートと同じアドレスにメールする |
| 予算アラート | 使いすぎ警報 | 常に見張っておきたい |

## 台帳（state）の置き場所

ここで作る S3 の `bootstrap/terraform.tfstate` に置きます（`main.tf` の `backend "s3"`）。
ただし**一番最初はその S3 がまだ無い**ので、最初だけ台帳を手元に置いて作り、あとから S3 へ移します。

## 実行のしかた

### 初めて作るとき

```bash
cd terraform/bootstrap
cp terraform.tfvars.example terraform.tfvars   # 中身を自分の値に書き換える

# ① 一時的に「台帳は手元に置く」という上書きファイルを作る
#    （*_override.tf は、ほかの .tf の設定を上書きする Terraform の仕組み。Git には入れない）
printf 'terraform {\n  backend "local" {}\n}\n' > backend_override.tf
terraform init
terraform plan     # 何が作られるか確認
terraform apply    # yes と入力すると作られる

# ② 上書きファイルを消して、台帳を S3 へ移す（「コピーしますか？」には yes）
BUCKET=$(terraform output -raw tf_state_bucket)   # 先にバケット名を控える（消した後は output が使えない）
rm backend_override.tf
terraform init -migrate-state -backend-config="bucket=$BUCKET"

terraform output   # GitHub に登録する値が表示される
```

### 2回目以降（設定を変えたとき）

```bash
aws sso login --profile calc-admin
cd terraform/bootstrap
terraform init -backend-config="bucket=<tf_state_bucket の値>"   # 別のパソコンで初めて使うときだけ
terraform plan
terraform apply
```

## 注意

- `terraform destroy` は基本的に実行しません。DynamoDB は削除保護がかかっているので、
  そのままでは消せないようになっています。
- GitHub のデプロイ用の権限は、必要な操作だけに絞っています。
  `envs/prod` に新しい種類の AWS サービスを足すと、デプロイが「権限がない（not authorized）」で失敗します。
  そのときは、エラーに出た操作を `main.tf` の `github_deploy` に足して、ここで apply します。

## ファイル

| ファイル | 中身 |
|---|---|
| `main.tf` | 作るものの設計図 |
| `variables.tf` | 入力（リポジトリ名・メールアドレス・予算など） |
| `outputs.tf` | GitHub に登録する値などを出力 |
| `terraform.tfvars.example` | 入力値の見本 |
