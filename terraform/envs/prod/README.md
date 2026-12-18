# terraform/envs/prod/ — 毎日作っては片付ける「お店」

電卓アプリを実際に動かす設備です。**動いている時間だけ料金がかかる**ので、
GitHub Actions が必要なときに作り（deploy）、毎晩0時に AWS 側の CodeBuild が壊します（destroy）。

## 作るもの

```
インターネット
     │
     ▼
┌─ VPC（敷地）─────────────────────────────────────┐
│   正門（インターネットゲートウェイ）              │
│        │                                        │
│   ALB（受付係）  ※2つの AZ にまたがって立つ       │
│     ├──▶ コンテナ（AZ-a のサブネット）──┐       │
│     └──▶ コンテナ（AZ-c のサブネット）──┤       │
└─────────────────────────────────────────│───────┘
                                          ▼
                             DynamoDB（bootstrap で作成済み）
```

中身は `modules/` の3つの部品を組み立てているだけです。

| 部品 | 中身 |
|---|---|
| `module "network"` | 敷地（VPC）・区画（サブネット ×2）・正門・道案内 |
| `module "alb"` | 受付係（ALB）とその門番 |
| `module "app"` | 店長（ECS）・コンテナの設計図・コンテナの門番 |

## bootstrap とのつながり

bootstrap で作った「倉庫・履歴ノート・業務日誌・社員証」は、ここでは**作らずに名前で探して使います**（`data` ブロック、または名前の文字列）。
そのため、prod を destroy しても、それらは消えません。

## 台帳（state）

S3 の `prod/terraform.tfstate` に保存されます。バケット名はリポジトリに書かず、
`terraform init -backend-config="bucket=..."` で実行時に渡します（GitHub の変数 `TF_STATE_BUCKET`）。

## 手元から動かす場合（普段は GitHub Actions に任せる）

```bash
cd terraform/envs/prod
terraform init -backend-config="bucket=<TF_STATE_BUCKET の値>"
terraform plan -var "image_tag=<ECR にあるイメージのタグ>"
```

## 別の環境（staging など）を増やすには

このフォルダをコピーして `envs/staging` を作り、`main.tf` の `local.env` を変えます。
bootstrap の `environments` にも `"staging"` を足して、履歴ノート（DynamoDB）を作っておきます。
