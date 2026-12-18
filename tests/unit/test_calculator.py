# calculator.py（計算部分）のテスト。
# AWS もサーバーも使わず、関数を直接呼んで答えを比べるだけの、いちばん単純なテスト。
import pytest

from app.calculator import CalculationError, calculate


# 「正しく計算できること」のテスト。
# parametrize で、下の表の1行ごとにテストが1回ずつ実行される（このテストだけで14回）。
#   expression ＝ 入力する式、expected ＝ 期待する答え
@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("1+2", "3"),
        ("10-3", "7"),
        ("4*5", "20"),
        ("10/4", "2.5"),
        ("2+3*4", "14"),  # 掛け算が先
        ("(2+3)*4", "20"),  # 括弧が先
        ("-5+2", "-3"),  # マイナスの数
        ("0.1+0.2", "0.3"),  # 浮動小数点誤差が出ないこと
        ("6÷3", "2"),  # 電卓の記号 ÷ も使える
        ("3×3", "9"),  # 電卓の記号 × も使える
        (" 1 + 1 ", "2"),  # 前後や間の空白は無視
        ("100", "100"),
        ("1-1", "0"),
        ("1/3", "0.3333333333333333333333333333"),  # 28桁で打ち切り
    ],
)
def test_calculate(expression, expected):
    assert calculate(expression) == expected


# 「間違った入力をきちんと断れること」のテスト。
# with pytest.raises(...) の中で CalculationError が起きれば合格、起きなければ不合格。
@pytest.mark.parametrize(
    "expression",
    [
        "",  # 空っぽ
        "1/0",  # 0で割る
        "0/0",
        "1+",  # 式が途中で終わっている
        "abc",  # 文字（変数）
        "__import__('os')",  # 危険なプログラム実行の試み → 必ず断る
        "2**10",  # べき乗は許可していない
        "1e400",  # 大きすぎて無限大になる数
        "1" * 201,  # 201文字（上限200文字を超える）
    ],
)
def test_calculate_invalid(expression):
    with pytest.raises(CalculationError):
        calculate(expression)
