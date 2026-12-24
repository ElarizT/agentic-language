import random

import pytest

from main import pack, unpack


def old_pack(text: str) -> str:
    """The packer before the fix (run cap 30), kept as a reference."""
    out = ""
    at = 0
    while at < len(text):
        run = 1
        while at + run < len(text) and run < 30 and text[at + run] == text[at]:
            run += 1
        if run >= 4:
            out += "~" + chr(ord("a") + run - 4) + text[at]
        elif text[at] == "~":
            out += "~~" * run
        else:
            out += text[at] * run
        at += run
    return out


@pytest.mark.parametrize("n", range(1, 100))
@pytest.mark.parametrize("ch", ["a", "~", "-", " "])
def test_runs_round_trip(n, ch):
    text = ch * n
    assert unpack(pack(text)) == text


def test_run_of_29_and_30_exact():
    assert pack("a" * 29) == "~za"
    assert pack("a" * 30) == "~zaa"
    assert unpack("~zaa") == "a" * 30


def test_no_length_letter_outside_a_to_z():
    for n in range(1, 200):
        packed = pack("x" * n)
        assert "{" not in packed


def test_mixed_text_round_trip():
    text = "~~~~" + "ab" * 3 + "~" + "z" * 45 + "~~ " + "-" * 4
    assert unpack(pack(text)) == text


def test_unpack_rejects_non_packed():
    assert unpack("~") is None
    assert unpack("~a") is None
    assert unpack("~{x") is None


def test_random_round_trip():
    rng = random.Random(1)
    for _ in range(3000):
        text = "".join(rng.choice("~ab-") * rng.randint(1, 40) for _ in range(rng.randint(0, 6)))
        assert unpack(pack(text)) == text


def test_unchanged_where_original_was_correct():
    rng = random.Random(2)
    for _ in range(3000):
        text = "".join(rng.choice("~ab") * rng.randint(1, 35) for _ in range(rng.randint(0, 5)))
        if unpack(old_pack(text)) == text:
            assert pack(text) == old_pack(text)
