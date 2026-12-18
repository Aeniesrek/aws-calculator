# =============================================================================
# アプリを「お弁当箱（Dockerイメージ）」に詰めるレシピ。
# 上から順に実行され、1行ごとに「層（レイヤー）」が積み重なっていく。
# 出来上がったイメージは ECR（倉庫）に置かれ、AWS の Fargate で動く。
# =============================================================================

# 土台：Python 3.12 が入った小さめ（slim）の Linux。ここから作り始める。
FROM python:3.12-slim

# 環境変数の設定。
#   PYTHONDONTWRITEBYTECODE=1 … .pyc（Pythonの中間ファイル）を作らない
#   PYTHONUNBUFFERED=1        … ログをためずにすぐ出す（CloudWatch Logs にすぐ届く）
#   PIP_NO_CACHE_DIR=1        … pip のダウンロード残骸を残さない（イメージを小さく）
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# 以降の作業場所（フォルダ）を /srv にする。
WORKDIR /srv
# 先に「買い物リスト」だけをコピーしてライブラリを入れる。
# アプリのコードより先にやるのは、コードだけ変えたときにこの重い手順を使い回せる（キャッシュ）ため。
COPY requirements.txt .
RUN pip install -r requirements.txt

# アプリ本体（app フォルダ）をコピーする。テストや Terraform は入れない（.dockerignore で除外）。
COPY app ./app

# root以外のユーザーで動かす（セキュリティ対策）
# ↑ root ＝ 何でもできる管理者。万一アプリが乗っ取られても、被害を小さくするため一般ユーザーで動かす。
RUN useradd --create-home --uid 10001 appuser
USER appuser

# ビルド時に外から渡せる値。GitHub Actions がコミットIDを渡し、画面にバージョンとして表示される。
ARG APP_VERSION=local
ENV APP_VERSION=${APP_VERSION}

# このコンテナは 8000 番の窓口（ポート）で待ち受ける、というメモ。
EXPOSE 8000
# コンテナが起動したら実行するコマンド。uvicorn（Webサーバー）で app/main.py の app を動かす。
#   --host 0.0.0.0           … コンテナの外（ALB）からの接続も受け付ける
#   --proxy-headers ...      … 受付係（ALB）経由で来た通信の、本当の送り主の情報を信用する
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
