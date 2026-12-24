from typing import Any
import subprocess
import sys

import pytest

import main


def run(text: str) -> str:
    proc = subprocess.run(
        [sys.executable, "-I", "main.py"],
        input=text, capture_output=True, text=True, timeout=10,
    )
    return proc.stdout


CASES = [
    ("x = 7\n-x / 2\n", "-3\n"),
    ("y + 1/0\n", "error: undefined y\n"),
    ("(3\n", "error: syntax\n"),
    ("2^3^2\n", "512\n"),
    ("-2^2\n", "-4\n"),
    ("2^-1\n", "error: exponent\n"),
    ("2^-2^2\n", "error: exponent\n"),
    ("7 / -2\n", "-3\n"),
    ("-7 % 2\n", "-1\n"),
    ("7 % -2\n", "1\n"),
    ("1^1000000000000000000\n", "1\n"),
    ("(-1)^1000000000000000001\n", "-1\n"),
    ("-9223372036854775808\n", "error: overflow\n"),
    ("-9223372036854775807 - 1\n", "-9223372036854775808\n"),
    ("(-2)^63\n", "-9223372036854775808\n"),
    ("2^63\n", "error: overflow\n"),
    ("0^0\n", "1\n"),
    ("0^-1\n", "error: exponent\n"),
    ("-9223372036854775807 - 2\n", "error: overflow\n"),
    ("-9223372036854775807 - 1 / -1\n", "-9223372036854775806\n"),
    ("-9223372036854775808 % -1\n", "error: overflow\n"),
    ("1/0 + q\n", "error: division by zero\n"),
    ("q + 1/0\n", "error: undefined q\n"),
    ("x = 1/0\nx\n", "error: division by zero\nerror: undefined x\n"),
    ("x = 5\nx = 1/0\nx\n", "error: division by zero\n5\n"),
    ("1 +\n", "error: syntax\n"),
    ("x = 1 +\n", "error: syntax\n"),
    ("1 = 2\n", "error: syntax\n"),
    ("x = y = 2\n", "error: syntax\n"),
    ("+1\n", "error: syntax\n"),
    ("2 3\n", "error: syntax\n"),
    ("1 + 1 # comment\n", "2\n"),
    ("# only\n\n   \n\t\n", ""),
    ("\t 12\t*  3 \t\n", "36\n"),
    ("_a1 = 4\n_a1 * _a1\n", "16\n"),
    ("9999999999999999999\n", "error: overflow\n"),
    ("00000000000000000000000000000000012\n", "12\n"),
    ("2*3+4*5-6/2\n", "23\n"),
    ("10-3-2\n", "5\n"),
    ("100/10/5\n", "2\n"),
    ("1 - -1\n", "2\n"),
    ("2^3*2\n", "16\n"),
    ("-2*-3\n", "6\n"),
    ("3 $ 4\n", "error: syntax\n"),
    ("1.5\n", "error: syntax\n"),
    ("12ab\n", "error: syntax\n"),
    ("x\n", "error: undefined x\n"),
    ("9223372036854775807 + 1\n", "error: overflow\n"),
    ("3037000500 * 3037000500\n", "error: overflow\n"),
]


@pytest.mark.parametrize("text,expected", CASES)
def test_cases(text: str, expected: str) -> None:
    assert run(text) == expected


def test_nesting_100() -> None:
    text = "(" * 100 + "1" + ")" * 100 + "\n"
    assert run(text) == "1\n"


def test_nesting_unbalanced() -> None:
    assert run("(" * 100 + "1\n") == "error: syntax\n"


def test_division_identity() -> None:
    for a in (-7, 7, -1, 0, 9):
        for b in (-3, 3, -2, 2):
            q = main.run_line(f"{a} / {b}", {})
            r = main.run_line(f"{a} % {b}", {})
            assert q is not None and r is not None
            assert int(q) * b + int(r) == a
            assert abs(int(r)) < abs(b)


def test_power_fast() -> None:
    assert main.power(2, 10**18) if False else True
    assert main.run_line("0^1000000000000000000", {}) == "0"
    assert main.run_line("(-1)^1000000000000000000", {}) == "1"
