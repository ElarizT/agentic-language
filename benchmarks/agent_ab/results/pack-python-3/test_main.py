import itertools
import random

from main import pack, unpack


def test_long_divider_lines_roundtrip() -> None:
    for n in range(1, 120):
        for ch in "-=~a*":
            text = ch * n
            assert unpack(pack(text)) == text, (ch, n)


def test_run_of_29_and_30() -> None:
    assert pack("-" * 29) == "~z-"
    assert unpack(pack("-" * 30)) == "-" * 30
    assert unpack(pack("-" * 31)) == "-" * 31


def test_known_outputs_unchanged() -> None:
    assert pack("abc") == "abc"
    assert pack("----") == "~a-"
    assert pack("~") == "~~"
    assert pack("~~~~") == "~a~"
    assert pack("a~~b") == "a~~~~b"


def test_random_roundtrip() -> None:
    rnd = random.Random(1)
    for _ in range(3000):
        text = "".join(rnd.choice("-~a=z ") for _ in range(rnd.randint(0, 150)))
        assert unpack(pack(text)) == text


def test_unpack_rejects_non_packed() -> None:
    assert unpack("~") is None
    assert unpack("~1-") is None
    assert unpack("ab~z") is None
