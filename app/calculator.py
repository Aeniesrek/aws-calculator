"""安全な四則演算エンジン。

eval() は任意コード実行の危険があるため使わず、ASTを解析して
許可した演算（+ - * / と括弧・単項マイナス）だけを計算する。
"""

from __future__ import annotations

import ast
import operator
from decimal import Decimal, DivisionByZero, InvalidOperation, getcontext

getcontext().prec = 28

MAX_EXPRESSION_LENGTH = 200

_BINARY_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}
_UNARY_OPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


class CalculationError(ValueError):
    """ユーザー入力が不正な場合に送出する。"""


def _eval_node(node: ast.AST) -> Decimal:
    if isinstance(node, ast.Expression):
        return _eval_node(node.body)
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return Decimal(str(node.value))
    if isinstance(node, ast.BinOp) and type(node.op) in _BINARY_OPS:
        left = _eval_node(node.left)
        right = _eval_node(node.right)
        try:
            return _BINARY_OPS[type(node.op)](left, right)
        except (DivisionByZero, ZeroDivisionError, InvalidOperation) as exc:
            raise CalculationError("0で割ることはできません") from exc
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
        return _UNARY_OPS[type(node.op)](_eval_node(node.operand))
    raise CalculationError("使用できない文字が含まれています")


def normalize(value: Decimal) -> str:
    """表示用に整形する（末尾の0や不要な小数点を削る）。"""
    if not value.is_finite():
        raise CalculationError("計算できない値です")
    if value.is_zero():
        return "0"
    value = value.normalize()
    # 桁が大きすぎる・小さすぎる場合は指数表記のまま返す
    if abs(value.adjusted()) >= getcontext().prec:
        return str(value)
    return format(value, "f")


def calculate(expression: str) -> str:
    """式を計算し、結果を文字列で返す。"""
    expr = (expression or "").strip().replace("×", "*").replace("÷", "/")
    if not expr:
        raise CalculationError("式が空です")
    if len(expr) > MAX_EXPRESSION_LENGTH:
        raise CalculationError(f"式は{MAX_EXPRESSION_LENGTH}文字以内にしてください")
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as exc:
        raise CalculationError("式の形式が正しくありません") from exc
    return normalize(_eval_node(tree))
