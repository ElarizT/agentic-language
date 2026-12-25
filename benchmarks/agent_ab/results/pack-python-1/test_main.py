import random

import pytest

from main import pack, unpack


@pytest.mark.parametrize("n", range(1, 130))
def test_runs_roundtrip(n: int) -> None:
    for ch in ("x", "~", "a", "\n", " "):
        text = ch * n
        assert unpack(pack(text)) == text


def test_long_divider_lines() -> None:
    text = "=" * 80 + "\n" + "-" * 45 + "\n" + "~" * 31 + "\n"
    assert unpack(pack(text)) == text


def test_run_of_29_and_30() -> None:
    assert pack("x" * 29) == "~zx"
    assert pack("x" * 30) == "~zxx"
    assert unpack("~zxx") == "x" * 30


def test_random_roundtrip() -> None:
    rnd = random.Random(1)
    alphabet = "ab~ \n=-"
    for _ in range(3000):
        text = "".join(rnd.choice(alphabet) * rnd.randint(1, 40)
                       for _ in range(rnd.randint(0, 8)))
        assert unpack(pack(text)) == text


def test_unpack_rejects_non_pack_data() -> None:
    assert unpack("~") is None
    assert unpack("~a") is None
    assert unpack("~{x") is None
