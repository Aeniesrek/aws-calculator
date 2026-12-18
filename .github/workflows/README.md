# .github/workflows/ — 自動で動くロボット係への指示書（GitHub Actions）

GitHub に push したときや、決まった時刻に、**GitHub が用意したパソコン（ランナー）で自動実行される手順書**です。
ここに置いた `.yml` ファイルを、GitHub が自動で読み込みます。

## 3つのワークフロー

| ファイル | いつ動く | 何をする |
|---|---|---|
| `ci.yml` | `develop`・`feature/〇〇` への push、`develop`・`main` への PR | テスト・コード検査・設計図の検査・お弁当箱の試作。main 宛ての PR では「マージしたら AWS で何が変わるか（plan）」も表示（**見るだけで、AWS は変更しない**） |
| `deploy.yml` | `main` への push、または手動 | テスト → お弁当箱を作って倉庫へ → AWS に建てる → ブラウザで確認 → 失敗したら1つ前に戻す |
| `destroy.yml` | 毎晩0時（日本時間）、または手動 | prod（お店）を全部片付けて、課金を止める |

```
feature/xxx ──push──▶ ci.yml（採点だけ）
     │
     └─PR─▶ develop ──PR─▶ main ──push──▶ deploy.yml（本番に公開）
                                              │
                                 毎晩0時 ──▶ destroy.yml（片付け）
```

## YAML の読み方（最低限）

```yaml
on:                 # いつ動くか（きっかけ）
  push:
    branches: [main]
jobs:               # 仕事のまとまり。何もしなければ同時に動く
  build:
    runs-on: ubuntu-latest     # どんなパソコンで動かすか
    needs: test                # 「test が成功してから」動く（順番の指定）
    steps:                     # 上から順に実行する手順
      - uses: actions/checkout@v4   # 他の人が作った部品（アクション）を使う
      - run: pytest                 # コマンドを実行する
```

- 字下げ（スペース）で親子関係を表します。**タブは使えません**。
- `${{ ... }}` は GitHub が実行前に値を埋め込む場所です。
  - `vars.〇〇` ＝ リポジトリの設定画面で登録した変数（`AWS_ROLE_ARN`、`AWS_PLAN_ROLE_ARN`、`TF_STATE_BUCKET`）
  - `github.sha` ＝ 今のコミットのID（40文字の英数字）
  - `steps.<id>.outputs.〇〇` / `needs.<job>.outputs.〇〇` ＝ 前の手順・前の仕事の結果

## AWS へのログイン（OIDC）

`deploy.yml` と `destroy.yml` は、AWS のパスワード（アクセスキー）を**一切保存していません**。

1. GitHub が「このワークフローは 〇〇 リポジトリの main ブランチで動いています」という**入館証（トークン）**を発行する
   （`permissions: id-token: write` は、この入館証の発行を許可する設定）
2. AWS がそれを確認し、条件に合えば**1時間だけ有効な社員証**を貸し出す
3. 時間が過ぎれば自動で無効になる

条件（どのリポジトリ・どのブランチなら許すか）は `terraform/bootstrap/main.tf` に書いてあります。

| 入館証 | 入れる条件 | できること |
|---|---|---|
| デプロイ用（`AWS_ROLE_ARN`） | main ブランチから動いているときだけ | 電卓アプリを建てる・壊す（必要な操作だけ） |
| PR 用（`AWS_PLAN_ROLE_ARN`） | このリポジトリの PR から動いているときだけ | 見るだけ（データの中身は見られない） |

## 夜間 destroy の「中継（relay）」

GitHub の予約実行（schedule）は、必ず**既定ブランチ**（このリポジトリでは `develop`）で動きます。
でも AWS は「main からだけ」入館を許可しています（develop のコードに AWS の権限を渡さないため）。

そこで `destroy.yml` は、develop で起動したら AWS には触らず、「main で destroy を動かして」と GitHub に頼むだけにしています。
Actions の画面では、夜中に Destroy (prod) が **2回**（develop の中継 → main の本番）並びますが、正常です。

## 実行結果の見方

GitHub のリポジトリ画面 → **Actions** タブ。緑の ✓ が成功、赤の ✗ が失敗です。
デプロイが成功すると、実行結果の **Summary** にアプリの URL が表示されます。
