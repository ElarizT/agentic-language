import subprocess
import sys

import pytest

from main import MAX, MIN

CASES = [
    ("x = 7\n-x / 2\ny + 1/0\n(3\n", "-3\nerror: undefined y\nerror: syntax\n"),
    ("-2^2\n2^3^2\n", "-4\n512\n"),
    ("2^-1\n", "error: exponent\n"),
    ("-2^-1\n", "error: exponent\n"),
    ("2^-(-3)\n", "8\n"),
    ("7/-2\n-7/2\n-7%2\n7%-2\n", "-3\n-3\n-1\n1\n"),
    ("-9223372036854775808\n", "error: overflow\n"),
    ("9223372036854775807\n", "9223372036854775807\n"),
    ("-9223372036854775807 - 1\n", "-9223372036854775808\n"),
    ("-9223372036854775807 - 2\n", "error: overflow\n"),
    ("9223372036854775808 - 1\n", "error: overflow\n"),
    ("(-9223372036854775807-1)/-1\n", "error: overflow\n"),
    ("(-9223372036854775807-1)%-1\n", "0\n"),
    ("1^1000000000000000000\n", "1\n"),
    ("(-1)^1000000000000000001\n", "-1\n"),
    ("(-1)^1000000000000000000\n", "1\n"),
    ("2^63\n", "error: overflow\n"),
    ("2^62\n", "4611686018427387904\n"),
    ("(-2)^63\n", "-9223372036854775808\n"),
    ("0^0\n0^5\n", "1\n0\n"),
    ("0^-1\n", "error: exponent\n"),
    ("2^1000000000000000000\n", "error: overflow\n"),
    ("1/0\n", "error: division by zero\n"),
    ("5%0\n", "error: division by zero\n"),
    ("x = 1/0\nx\n", "error: division by zero\nerror: undefined x\n"),
    ("x = 5\nx = x + 1\nx\n", "6\n"),
    ("x = 5\nx = y\nx\n", "error: undefined y\n5\n"),
    ("x = 3 # c\n# only\n   # indented\n", ""),
    ("\n\t \t\n", ""),
    ("a = 1 = 2\n", "error: syntax\n"),
    ("1 2\n", "error: syntax\n"),
    ("2^3^\n", "error: syntax\n"),
    ("+1\n", "error: syntax\n"),
    ("1a\n", "error: syntax\n"),
    ("(1))\n", "error: syntax\n"),
    ("()\n", "error: syntax\n"),
    ("= 5\n", "error: syntax\n"),
    ("(x) = 3\n", "error: syntax\n"),
    ("1.5\n", "error: syntax\n"),
    ("_a1 = 4\n_a1*2\n", "8\n"),
    ("(((1)))\n", "1\n"),
    ("00000000000000000000000000001\n", "1\n"),
    ("9223372036854775807 + 1 + undefX\n", "error: overflow\n"),
    ("undefA + 1/0\n", "error: undefined undefA\n"),
    ("1/0 + undefX\n", "error: division by zero\n"),
    ("undefA * undefB\n", "error: undefined undefA\n"),
    ("2 - 3 - 4\n2 * 3 / 4 * 5\n", "-5\n5\n"),
    ("10 - 2 * 3 ^ 2\n", "-8\n"),
    ("2^3*2\n", "16\n"),
    ("-3^2^-1\n", "error: exponent\n"),
    ("1 - -1\n", "2\n"),
    ("--3\n", "3\n"),
    ("2^--2\n", "4\n"),
    ("x = -9223372036854775807 - 1\ny = x\ny\n", "-9223372036854775808\n"),
    ("x = -9223372036854775807 - 1\n-x\n", "error: overflow\n"),
    ("1 +\n", "error: syntax\n"),
    ("1 + 2 # 3 +\n", "3\n"),
    ("x=2\nx *\t3\n", "6\n"),
]


@pytest.mark.parametrize("src,expected", CASES)
def test_program(src, expected):
    res = subprocess.run(
        [sys.executable, "-I", "main.py"],
        input=src.encode(),
        capture_output=True,
        timeout=10,
    )
    assert res.stdout.decode() == expected


def test_deep_parens():
    src = "(" * 100 + "1" + ")" * 100 + "\n"
    res = subprocess.run([sys.executable, "-I", "main.py"], input=src.encode(), capture_output=True, timeout=10)
    assert res.stdout.decode() == "1\n"


def test_long_chain():
    src = "+".join(["1"] * 20000) + "\n"
    res = subprocess.run([sys.executable, "-I", "main.py"], input=src.encode(), capture_output=True, timeout=10)
    assert res.stdout.decode() == "20000\n"


def test_limits_constants():
    assert MAX == 2**63 - 1 and MIN == -(2**63)
