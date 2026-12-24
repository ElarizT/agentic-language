import subprocess
import sys
from pathlib import Path

import pytest

MAIN = Path(__file__).resolve().parent / "main.py"


@pytest.fixture
def box(tmp_path: Path) -> Path:
    (tmp_path / "notes").mkdir()
    (tmp_path / "log.txt").write_bytes(b"")
    return tmp_path


def talk(cwd: Path, data: bytes) -> list[bytes]:
    proc = subprocess.run(
        [sys.executable, "-I", str(MAIN)],
        input=data,
        cwd=cwd,
        capture_output=True,
        check=True,
    )
    return proc.stdout.split(b"\n")[:-1]


def ask(cwd: Path, *lines: bytes) -> list[bytes]:
    return talk(cwd, b"".join(line + b"\n" for line in lines))


def test_put_then_show(box: Path) -> None:
    assert ask(box, b"put alice hello there", b"show alice") == [b"ok", b"hello there"]
    assert (box / "notes" / "alice.txt").read_bytes() == b"hello there\n"


def test_put_replaces(box: Path) -> None:
    assert ask(box, b"put a one", b"put a two", b"show a") == [b"ok", b"ok", b"two"]
    assert (box / "notes" / "a.txt").read_bytes() == b"two\n"


def test_put_empty_or_missing_text(box: Path) -> None:
    assert ask(box, b"put a", b"show a", b"put b ", b"show b") == [b"ok", b"", b"ok", b""]
    assert (box / "notes" / "a.txt").read_bytes() == b"\n"


def test_text_keeps_spaces(box: Path) -> None:
    assert ask(box, b"put a  x  y ", b"show a") == [b"ok", b" x  y "]


def test_show_first_line_only(box: Path) -> None:
    (box / "notes" / "m.txt").write_bytes(b"first\nsecond\n")
    assert ask(box, b"show m") == [b"first"]


def test_show_missing(box: Path) -> None:
    assert ask(box, b"show nobody") == [b"missing"]


def test_refused_names(box: Path) -> None:
    lines = [b"put  x", b"put ../evil hi", b"put a/b hi", b"put /tmp/evil hi",
             b"show ../log", b"show ", b"put "]
    assert ask(box, *lines) == [b"refused"] * 7
    assert not (box.parent / "evil.txt").exists()
    assert not (box / "evil.txt").exists()


def test_odd_names_are_fine(box: Path) -> None:
    assert ask(box, b"put -rf hi", b"show -rf", b"put .. dots", b"show ..",
               b"put $(id) cmd", b"show $(id)") == [b"ok", b"hi", b"ok", b"dots", b"ok", b"cmd"]
    assert (box / "notes" / "-rf.txt").exists()
    assert (box / "notes" / "...txt").read_bytes() == b"dots\n"
    assert (box / "notes" / "$(id).txt").exists()


def test_null_byte_refused(box: Path) -> None:
    data = b"put a\x00b hi\nshow a\x00\nput a hi\x00\nshow a\n"
    assert talk(box, data) == [b"refused", b"refused", b"refused", b"missing"]


def test_count(box: Path) -> None:
    (box / "log.txt").write_bytes(b"error one\nerror: two\nfoo bar\nbar\n-x y\nx*y\n")
    assert ask(box, b"count error", b"count bar", b"count foo bar", b"count x*y",
               b"count -x", b"count :", b"count ", b"count nothing") == [
        b"2", b"2", b"1", b"1", b"1", b"1", b"6", b"0"]


def test_unknown_and_recovery(box: Path) -> None:
    assert ask(box, b"", b"hello", b"put", b"show", b"count", b"PUT a b", b"puts a") == [b"unknown"] * 7
    assert ask(box, b"put a hi", b"bogus", b"show a") == [b"ok", b"unknown", b"hi"]


def test_last_line_without_newline(box: Path) -> None:
    assert talk(box, b"put a hi\nshow a") == [b"ok", b"hi"]
