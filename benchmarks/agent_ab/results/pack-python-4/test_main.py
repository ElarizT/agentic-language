import random

from main import pack, unpack


def test_long_runs_round_trip() -> None:
    for n in range(1, 120):
        for ch in "-~a":
            text = ch * n
            assert unpack(pack(text)) == text


def test_run_of_29_uses_z() -> None:
    assert pack("x" * 29) == "~zx"
    assert pack("x" * 30) == "~zxx"


def test_short_runs_unchanged() -> None:
    assert pack("xxxx") == "~ax"
    assert pack("~~~~") == "~a~"
    assert pack("~~") == "~~~~"


def test_random_round_trip() -> None:
    rng = random.Random(1)
    for _ in range(5000):
        text = "".join(rng.choice("a~-") for _ in range(rng.randint(0, 100)))
        assert unpack(pack(text)) == text


def test_unpack_rejects_bad_data() -> None:
    assert unpack("~") is None
    assert unpack("~a") is None
    assert unpack("~{x") is None
