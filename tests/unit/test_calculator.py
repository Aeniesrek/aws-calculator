import pytest

from app.calculator import CalculationError, calculate


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("1+2", "3"),
        ("10-3", "7"),
        ("4*5", "20"),
        ("10/4", "2.5"),
        ("2+3*4", "14"),
        ("(2+3)*4", "20"),
        ("-5+2", "-3"),
        ("0.1+0.2", "0.3"),  # 浮動小数点誤差が出ないこと
        ("6÷3", "2"),
        ("3×3", "9"),
        (" 1 + 1 ", "2"),
        ("100", "100"),
        ("1-1", "0"),
        ("1/3", "0.3333333333333333333333333333"),
    ],
)
def test_calculate(expression, expected):
    assert calculate(expression) == expected


@pytest.mark.parametrize(
    "expression",
    [
        "",
        "1/0",
        "0/0",
        "1+",
        "abc",
        "__import__('os')",
        "2**10",
        "1e400",
        "1" * 201,
    ],
)
def test_calculate_invalid(expression):
    with pytest.raises(CalculationError):
        calculate(expression)
