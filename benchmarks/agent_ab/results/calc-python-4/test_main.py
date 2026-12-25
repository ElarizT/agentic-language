import os
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))


def run(text: str) -> str:
    r = subprocess.run(
        [sys.executable, "-I", os.path.join(HERE, "main.py")],
        input=text.encode(),
        capture_output=True,
        check=True,
    )
    return r.stdout.decode()


CASES = [
    ("x = 7\n-x / 2\ny + 1/0\n(3\n", "-3\nerror: undefined y\nerror: syntax\n"),
    ("-2^2\n2^3^2\n2^-1\n", "-4\n512\nerror: exponent\n"),
    ("-7 % 3\n7 % -3\n-7/2\n", "-1\n1\n-3\n"),
    ("-9223372036854775808\n", "error: overflow\n"),
    ("9223372036854775807 + 0\n(-2)^63\n(-2)^64\n", "9223372036854775807\n-9223372036854775808\nerror: overflow\n"),
    ("(-9223372036854775807-1)/-1\n", "error: overflow\n"),
    ("(-9223372036854775807-1)%-1\n", "0\n"),
    ("1^1000000000000000000\n0^0\n", "1\n1\n"),
    ("# c\n   \n\t\n", ""),
    ("y = 1/0\ny\n", "error: division by zero\nerror: undefined y\n"),
    ("z=1 2\n", "error: syntax\n"),
    ("q = 9223372036854775807*2\nq\n", "error: overflow\nerror: undefined q\n"),
    ("5 - - 3\n2^--1\n", "8\n2\n"),
    ("2^0\n1^-1\n", "1\nerror: exponent\n"),
    ("\tt\t=\t(  5 )\t\nt\n", "5\n"),
    ("12abc\n", "error: syntax\n"),
    ("= 3\n3 = x\n", "error: syntax\nerror: syntax\n"),
    ("1 $ 2\n", "error: syntax\n"),
    ("(" * 100 + "1" + ")" * 100 + "\n", "1\n"),
    ("(" * 100 + "1" + ")" * 99 + "\n", "error: syntax\n"),
    ("1 # 2 +\n", "1\n"),
]


@pytest.mark.parametrize("text,expected", CASES)
def test_cases(text: str, expected: str) -> None:
    assert run(text) == expected


def test_division_truncates_toward_zero() -> None:
    out = run("-7/2\n-7%2\n7/-2\n7%-2\n")
    assert out == "-3\n-1\n-3\n1\n"


def test_failed_assignment_keeps_value() -> None:
    assert run("a = 4\na = 1/0\na\n") == "error: division by zero\n4\n"


def test_long_power_chain_is_fast() -> None:
    assert run("1" + "^1" * 50000 + "\n") == "1\n"
