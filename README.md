# AWS Calculator

> 📘 **はじめて読む人へ**: まず [docs/beginner-guide.md](docs/beginner-guide.md)（用語集・全体図つき）を読んでください。
> 各フォルダにも、そのフォルダの役割を説明した `README.md` があります。

AWS上で動く電卓Webアプリ。請負開発の雛形として、以下をひと通り備えています。

| 要件 | 実装 |
|---|---|
| アプリ | Python / FastAPI（`app/`） |
| 記録機能 | DynamoDB（Repositoryパターンで保存先を差し替え可能） |
| 可用性 | 2つのAZにECS Fargateタスクを1台ずつ配置し、ALBで振り分け |
| IaC | Terraform（`terraform/`） |
| CI | develop／feature ブランチ → ruff＋pytest＋Terraform検証＋Dockerビルド |
| CD | main ブランチ → pytest → AWSへデプロイ → Selenium |
| コスト対策 | NAT Gatewayなし、Fargate Spot、毎晩0時に自動destroy、予算アラート |

## 構成

```
GitHub ──(OIDC)──> AWS
                    ├─ bootstrap層（壊さない）: S3(tfstate) / ECR / DynamoDB / IAM / Budgets
                    └─ prod層（使う時だけ）  : VPC / ALB / ECS Fargate ×2 (AZ-a, AZ-c)

ブラウザ → ALB ─┬─> Fargate (AZ-a) ─┐
                └─> Fargate (AZ-c) ─┴─> DynamoDB
```

```
app/                 アプリ本体（calculator=計算 / repository=保存層 / main=API）
tests/unit/          pytest（CIで実行。AWS不要）
tests/e2e/           Selenium（デプロイ後に実行）
terraform/bootstrap/ 最初に1回だけ手元から実行
terraform/envs/prod/ GitHub Actionsが apply / destroy する
terraform/modules/   network / alb / ecs_service（環境間で共有）
.github/workflows/   ci.yml / deploy.yml / destroy.yml
```

## ローカル開発

```bash
python -m venv .venv && .venv/Scripts/activate   # macOS/Linux は source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload            # http://127.0.0.1:8000 （履歴はメモリ保存）
pytest                                   # ユニットテスト
BASE_URL=http://127.0.0.1:8000 pytest tests/e2e   # ブラウザテスト
```

## 初回セットアップ（1回だけ）

1. 手元のAWS CLIにログインする（IAM Identity Center＝一時認証。アクセスキーは作らない）
   ```bash
   aws configure sso                                   # 初回のみ。profile名は calc-admin
   aws sso login --profile calc-admin                  # 2回目以降はこれだけ
   export AWS_PROFILE=calc-admin                       # PowerShellなら $env:AWS_PROFILE="calc-admin"
   aws sts get-caller-identity                         # ログインできたか確認
   ```
   ※ 権限は許可セット `AdministratorAccess`。CI/CD は GitHub OIDC ロールを使うためキー不要。
2. bootstrap層を作成する
   ```bash
   cd terraform/bootstrap
   cp terraform.tfvars.example terraform.tfvars   # github_repo と budget_email を記入
   terraform init && terraform apply
   ```
   ※ `terraform.tfstate` はこのフォルダにローカル保存されます。消さないでください。
3. GitHubのリポジトリ変数（Settings → Secrets and variables → Actions → Variables）に以下を登録する
   - `AWS_ROLE_ARN` ＝ 出力された `github_deploy_role_arn`
   - `TF_STATE_BUCKET` ＝ 出力された `tf_state_bucket`
4. main に push すると、デプロイからSeleniumテストまで自動で実行されます。URLはActionsのSummaryに出ます。

## 日々の運用

| やりたいこと | 方法 |
|---|---|
| 起動する | Actions → Deploy (prod) → Run workflow |
| 止める（課金停止） | Actions → Destroy (prod) → Run workflow（毎晩0時にも自動で実行） |
| 機能開発 | `feature/xxx` ブランチ → develop にPR（CI）→ main にマージ（デプロイ） |

## 拡張のしかた

- **環境を増やす**: `terraform/envs/prod` をコピーして `envs/staging` を作り、`local.env` を変更。bootstrap の `environments` にも追加します。
- **独自ドメインとHTTPS**: ACM証明書を作成し、`certificate_arn` を渡すとHTTPSが有効になり、HTTPはHTTPSへリダイレクトされます。
- **RDBへ移行**: `app/repository.py` にクラスを追加し、`HISTORY_BACKEND` で切り替えます。
- **プライベートサブネット化**: `modules/network` にNAT GatewayまたはVPCエンドポイントを追加します（費用が上がります）。
