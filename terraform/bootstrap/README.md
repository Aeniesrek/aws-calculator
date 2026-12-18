# terraform/bootstrap/ — 最初に1回だけ作る「土台」

`envs/prod`（お店）を GitHub Actions で自動で建てるために、**先に用意しておく必要があるもの**を作ります。
ここで作るものは毎晩の destroy でも**消しません**。

## 作るもの

| リソース | たとえ | なぜ土台に置くのか |
|---|---|---|
| S3 バケット（tfstate 用） | 建築業者の台帳を入れるロッカー | prod の台帳の置き場所。prod より先に必要 |
| ECR リポジトリ | お弁当箱（Docker イメージ）の倉庫 | 毎晩消すと、過去のイメージが全部消える |
| DynamoDB テーブル | 履歴ノート | 毎晩消すと、計算履歴が全部消える |
| IAM ロール（ECS 用 ×2） | コンテナの社員証 | 権限の管理は人がやるべき（自動化ロボットには作らせない） |
| OIDC プロバイダ＋IAM ロール（GitHub 用） | GitHub Actions の入館証 | これがないと GitHub が AWS に入れない |
| 予算アラート | 使いすぎ警報 | 常に見張っておきたい |

## 実行のしかた

```bash
cd terraform/bootstrap
cp terraform.tfvars.example terraform.tfvars   # 中身を自分の値に書き換える
terraform init
terraform plan     # 何が作られるか確認
terraform apply    # yes と入力すると作られる
terraform output   # GitHub に登録する値が表示される
```

## 注意

- **台帳（`terraform.tfstate`）がこのフォルダに保存されます。消さないでください。**
  消すと、ここで作ったものを Terraform で管理できなくなります。
  （台帳を置く S3 をここで作るので、最初はパソコンに置くしかないためです）
- `terraform destroy` は基本的に実行しません。DynamoDB は削除保護がかかっているので、
  そのままでは消せないようになっています。

## ファイル

| ファイル | 中身 |
|---|---|
| `main.tf` | 作るものの設計図 |
| `variables.tf` | 入力（リポジトリ名・メールアドレス・予算など） |
| `outputs.tf` | GitHub に登録する値などを出力 |
| `terraform.tfvars.example` | 入力値の見本 |
