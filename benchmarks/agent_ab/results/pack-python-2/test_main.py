import random

from main import pack, unpack


def test_long_divider_lines_round_trip() -> None:
    for n in range(1, 200):
        for ch in ("=", "-", "~", "a", "*"):
            t = ch * n
            assert unpack(pack(t)) == t, (ch, n)


def test_run_of_29_and_30_pack() -> None:
    assert pack("=" * 29) == "~z="
    assert pack("=" * 30) == "~z=="
    assert unpack(pack("=" * 30)) == "=" * 30


def test_random_round_trip() -> None:
    rng = random.Random(1)
    alphabet = "~~~ab=- \n\u00e9"
    for _ in range(3000):
        t = "".join(rng.choice(alphabet) * rng.randint(1, 40) for _ in range(rng.randint(0, 6)))
        assert unpack(pack(t)) == t, t


def test_unpack_rejects_malformed() -> None:
    assert unpack("~") is None
    assert unpack("~a") is None
    assert unpack("~1x") is None
    assert unpack("~~") == "~"


def test_empty() -> None:
    assert pack("") == ""
    assert unpack("") == ""
