# tests/ — 自動テスト（pytest）

プログラムが正しく動くかを、人の代わりに自動でチェックする「採点係」です。
コードを変えるたびに GitHub Actions が実行し、1つでも不合格なら本番に公開しません。

## pytest の基本（これだけ覚えればOK）

| 書き方 | 意味 |
|---|---|
| `def test_〇〇():` | 名前が `test_` で始まる関数を、pytest が自動で見つけて実行する |
| `assert 条件` | 条件が正しくなければ「不合格」。例: `assert 1 + 1 == 2` |
| `with pytest.raises(エラー):` | 「この中でエラーが起きれば合格」（間違った入力をはじけるかの確認） |
| `@pytest.fixture` | テストの**準備と片付け**を共通化する。テスト関数の引数に名前を書くと自動で渡される |
| `yield` | fixture の中で「ここでテストを実行する」区切り。前が準備、後が片付け |
| `@pytest.mark.parametrize` | 1つのテストを、入力を変えて何回も実行する |
| `monkeypatch` | 環境変数などを、テストの間だけ書き換える（終わると元に戻る） |
| `pytest.mark.skipif` | 条件を満たすときはテストを飛ばす |

## フォルダ構成と、テストの種類

```
tests/
├─ unit/                          … 「部品」単位のテスト。AWS もネットも不要で、数秒で終わる
│   ├─ test_calculator.py         … 計算が正しいか（calculator.py）
│   ├─ test_api.py                … URL に送ったら正しく返るか（main.py）
│   └─ test_repository_dynamodb.py … DynamoDB への保存・読み出し（偽物の AWS を使う）
└─ e2e/                           … 「端から端まで（End to End）」のテスト
    └─ test_browser.py            … 本物の AWS に公開した画面を、本物のブラウザで操作する
```

### テストピラミッド

```
        /\        E2E（少なめ）   本物に近いが、遅くて壊れやすい
       /  \
      /----\      API・DB（中くらい）
     /      \
    /--------\    部品（多め）    速くて原因が分かりやすい
```

下ほど数を多く、上ほど少なくするのが良いとされています。
このリポジトリも、計算のテストが一番多く、ブラウザのテストは4つだけです。

## 実行のしかた

```bash
pytest                                         # unit だけ実行（pyproject.toml で tests/unit を指定）
pytest -v                                      # 1つずつ名前を表示
pytest tests/unit/test_calculator.py           # ファイルを指定
pytest -k history                              # 名前に history を含むテストだけ
BASE_URL=http://127.0.0.1:8000 pytest tests/e2e  # E2E（先にアプリを起動しておく）
```

結果の見方: `.` ＝合格、`F` ＝不合格、`s` ＝スキップ、`E` ＝準備（fixture）の段階でエラー。
