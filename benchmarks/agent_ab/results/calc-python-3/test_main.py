from main import process

MAX = "9223372036854775807"
MIN = "-9223372036854775808"


def run(text: str) -> list[str]:
    return process(text).splitlines()


def test_examples() -> None:
    assert run("x = 7\n-x / 2\ny + 1/0\n(3\n") == ["-3", "error: undefined y", "error: syntax"]


def test_precedence() -> None:
    assert run("-2^2") == ["-4"]
    assert run("2^3^2") == ["512"]
    assert run("2*-3") == ["-6"]
    assert run("2--3") == ["5"]
    assert run("2^-2^2") == ["error: exponent"]
    assert run("1+2*3-4/2") == ["5"]
    assert run("10-4-3") == ["3"]
    assert run("100/10/5") == ["2"]
    assert run("(2)^(3)") == ["8"]
    assert run("--2") == ["2"]


def test_division_truncates() -> None:
    assert run("7/-2\n-7/2\n-7 % 2\n7 % -2\n-7 % -2") == ["-3", "-3", "-1", "1", "-1"]
    for a in (-7, 7, -8, 0):
        for b in (-3, 3, 2, -2):
            q, r = run(f"({a})/({b})\n({a})%({b})")
            assert int(q) * b + int(r) == a


def test_division_by_zero() -> None:
    assert run("5/0\n5%0") == ["error: division by zero"] * 2
    assert run("1/0 + y") == ["error: division by zero"]
    assert run("y + 1/0") == ["error: undefined y"]
    assert run("1/0 + 2^-1") == ["error: division by zero"]
    assert run("2^-1 + y") == ["error: exponent"]
    assert run("2^-y") == ["error: undefined y"]


def test_failed_assignment_keeps_variable() -> None:
    assert run("x = 1/0\nx") == ["error: division by zero", "error: undefined x"]
    assert run("x = 5\nx = x + y\nx") == ["error: undefined y", "5"]


def test_overflow() -> None:
    assert run(MIN) == ["error: overflow"]
    assert run(MAX) == [MAX]
    assert run("99999999999999999999") == ["error: overflow"]
    assert run("00000000000000000000001") == ["1"]
    assert run(f"{MAX}+1") == ["error: overflow"]
    assert run(f"-{MIN}") == ["error: overflow"]
    assert run(f"x = -{MAX} - 1\nx\n-x\nx / -1\nx % -1") == [MIN, "error: overflow", "error: overflow", "0"]
    assert run("4611686018427387904*2") == ["error: overflow"]
    assert run("3037000499*3037000499") == ["9223372030926249001"]
    assert run("99999999999999999999 + y") == ["error: overflow"]
    assert run("y + 99999999999999999999") == ["error: undefined y"]


def test_power() -> None:
    assert run("1^1000000000000000000") == ["1"]
    assert run("(-1)^1000000000000000001") == ["-1"]
    assert run("(-1)^1000000000000000000") == ["1"]
    assert run("0^0") == ["1"]
    assert run("0^1000000000000000000") == ["0"]
    assert run("2^63") == ["error: overflow"]
    assert run("(-2)^63") == [MIN]
    assert run("2^64") == ["error: overflow"]
    assert run("2^1000000000000000000") == ["error: overflow"]
    assert run("1^-1") == ["error: exponent"]
    assert run("0^-1") == ["error: exponent"]
    assert run("2^(-1)") == ["error: exponent"]
    assert run("3^4") == ["81"]


def test_names() -> None:
    assert run("_a1 = 4\n_a1*2") == ["8"]
    assert run("x=5\nx") == ["5"]
    assert run("x\t=\t5\t\n  x  ") == ["5"]
    assert run("q") == ["error: undefined q"]
    assert run("1x = 2") == ["error: syntax"]
    assert run("007") == ["7"]


def test_comments_and_blank() -> None:
    assert run("#c\n   # x\n\t \t\n\n") == []
    assert run("x = 3 # c\nx # d\nx # e") == ["3", "3"]
    assert run("y = 3 # c\ny # d") == ["3"]
    assert run("z # d") == ["error: undefined z"]


def test_syntax() -> None:
    for bad in ["1 = 2", "x = y = 3", "x == 3", "x =", "=", "a b", "1 2", "()",
                "1 +", "2^", "$", "x = (1", "(2)(3)", "é", "1.5", "x = 1 ) ",
                "-", "2 ^ * 3", "x y = 3", "\r", "(x = 3)", "x=\x0b1"]:
        assert run(bad) == ["error: syntax"], bad


def test_order_of_evaluation() -> None:
    assert run("a + b") == ["error: undefined a"]
    assert run("(1/0)*x") == ["error: division by zero"]
    assert run("x * (1/0)") == ["error: undefined x"]


def test_deep_nesting() -> None:
    assert run("(" * 100 + "1" + ")" * 100) == ["1"]
    assert run("-" * 1001 + "1") == ["-1"]
    assert run("1" + "+1" * 500) == ["501"]
