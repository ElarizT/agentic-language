import sys
import threading

import pytest

from main import Env, answer


def run_lines(*lines: str) -> list[str]:
    env: Env = {}
    out = []
    for line in lines:
        r = answer(line, env)
        if r is not None:
            out.append(r)
    return out


@pytest.mark.parametrize(
    "src, expected",
    [
        ("x = 7\n-x / 2", ["-3"]),
        ("y + 1/0", ["error: undefined y"]),
        ("(3", ["error: syntax"]),
        ("-2^2", ["-4"]),
        ("2^3^2", ["512"]),
        ("2^-1", ["error: exponent"]),
        ("0^-1", ["error: exponent"]),
        ("0^0", ["1"]),
        ("(-2)^63", ["-9223372036854775808"]),
        ("2^63", ["error: overflow"]),
        ("(-2)^64", ["error: overflow"]),
        ("1^1000000000000000000", ["1"]),
        ("(-1)^1000000000000000001", ["-1"]),
        ("2^1000000000000000000", ["error: overflow"]),
        ("-7 / 2", ["-3"]),
        ("7 / -2", ["-3"]),
        ("-7 % 3", ["-1"]),
        ("7 % -3", ["1"]),
        ("-9223372036854775808", ["error: overflow"]),
        ("-9223372036854775807 - 1", ["-9223372036854775808"]),
        ("-(-9223372036854775807 - 1)", ["error: overflow"]),
        ("-9223372036854775807 - 1 / -1", ["-9223372036854775806"]),
        ("(-9223372036854775807 - 1) / -1", ["error: overflow"]),
        ("(-9223372036854775807 - 1) % -1", ["0"]),
        ("9223372036854775807 + 1", ["error: overflow"]),
        ("1/0", ["error: division by zero"]),
        ("1 % 0", ["error: division by zero"]),
        ("1/0 + y", ["error: division by zero"]),
        ("y / 0", ["error: undefined y"]),
        ("99999999999999999999 + y", ["error: overflow"]),
        ("y + 99999999999999999999", ["error: undefined y"]),
        ("2 - -3", ["5"]),
        ("2*-3", ["-6"]),
        ("--3", ["3"]),
        ("2^--1", ["2"]),
        ("10 - 3 - 2", ["5"]),
        ("8 / 2 / 2", ["2"]),
        ("", []),
        ("   \t  ", []),
        ("# just a comment", []),
        ("x = 3 # set x", []),
        ("x", ["error: undefined x"]),
        ("1 = 2", ["error: syntax"]),
        ("x = = 3", ["error: syntax"]),
        ("x=", ["error: syntax"]),
        ("a b = 1", ["error: syntax"]),
        ("1x", ["error: syntax"]),
        ("x == 3", ["error: syntax"]),
        ("x = 2 ^ -1", ["error: exponent"]),
        ("_1 = 5\n_1 * _1", ["25"]),
        ("1 +", ["error: syntax"]),
        ("()", ["error: syntax"]),
        ("2 $ 3", ["error: syntax"]),
        ("0000000000000000000000000000000000000000000012", ["12"]),
        ("1\t+\t2", ["3"]),
    ],
)
def test_cases(src: str, expected: list[str]) -> None:
    assert run_lines(*src.split("\n")) == expected


def test_failed_assignment_keeps_old_value() -> None:
    assert run_lines("x = 4", "x = 1/0", "x", "x = 2^63", "x") == [
        "error: division by zero",
        "4",
        "error: overflow",
        "4",
    ]


def test_assignment_then_use() -> None:
    assert run_lines("a = 2", "b = a ^ 10", "b % 1000") == ["24"]


def test_deep_parentheses() -> None:
    depth = 100
    src = "(" * depth + "5" + ")" * depth
    assert run_lines(src) == ["5"]


def test_very_deep_unary() -> None:
    # Run in a worker with a large stack, as main.run() does.
    result: list[list[str]] = []
    sys.setrecursionlimit(1_000_000)
    threading.stack_size(256 * 1024 * 1024)
    t = threading.Thread(target=lambda: result.append(run_lines("-" * 5001 + "1")))
    t.start()
    t.join()
    assert result == [["-1"]]


def test_remainder_identity() -> None:
    for a in (-7, 7, -1, 0, 13):
        for b in (-3, 3, -2, 5):
            q = run_lines(f"{a} / {b}")[0]
            r = run_lines(f"{a} % {b}")[0]
            assert int(q) * b + int(r) == a
