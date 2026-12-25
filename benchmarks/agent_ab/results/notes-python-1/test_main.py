import os
import subprocess
import sys
from pathlib import Path

import pytest

MAIN = Path(__file__).resolve().parent / "main.py"


@pytest.fixture
def workdir(tmp_path: Path) -> Path:
    (tmp_path / "notes").mkdir()
    (tmp_path / "log.txt").write_bytes(b"hello world\nhello\nHello world\na.b*c\nx -rf y\n")
    return tmp_path


def run(workdir: Path, data: bytes) -> list[bytes]:
    proc = subprocess.run(
        [sys.executable, "-I", str(MAIN)],
        input=data,
        cwd=workdir,
        capture_output=True,
        timeout=60,
        check=True,
    )
    return proc.stdout.split(b"\n")[:-1]


def test_put_and_show(workdir: Path) -> None:
    assert run(workdir, b"put alice hi there\nshow alice\n") == [b"ok", b"hi there"]
    assert (workdir / "notes" / "alice.txt").read_bytes() == b"hi there\n"


def test_put_replaces(workdir: Path) -> None:
    assert run(workdir, b"put a one\nput a two\nshow a\n") == [b"ok", b"ok", b"two"]


def test_put_empty_and_missing_text(workdir: Path) -> None:
    assert run(workdir, b"put a\nshow a\nput b \nshow b\n") == [b"ok", b"", b"ok", b""]
    assert (workdir / "notes" / "a.txt").read_bytes() == b"\n"


def test_put_text_keeps_spaces(workdir: Path) -> None:
    assert run(workdir, b"put a   x  y \nshow a\n") == [b"ok", b"  x  y "]


def test_show_missing(workdir: Path) -> None:
    assert run(workdir, b"show nobody\n") == [b"missing"]


def test_odd_names_are_fine(workdir: Path) -> None:
    out = run(workdir, b"put -rf v\nput .. w\nput $(id) z\nshow -rf\nshow ..\nshow $(id)\n")
    assert out == [b"ok", b"ok", b"ok", b"v", b"w", b"z"]


def test_refused_names(workdir: Path) -> None:
    out = run(
        workdir,
        b"put ../x y\nput /tmp/x y\nput a/b y\nput  y\nput \nshow ../log.txt\nshow \nshow a/b\n",
    )
    assert out == [b"refused"] * 8
    assert not (workdir / "x.txt").exists()


def test_null_byte_refused(workdir: Path) -> None:
    out = run(workdir, b"put a\x00b hi\nshow a\x00\ncount hel\x00lo\n")
    assert out == [b"refused"] * 3


def test_refused_does_not_stop_processing(workdir: Path) -> None:
    assert run(workdir, b"put ../q z\nput ok fine\nshow ok\n") == [b"refused", b"ok", b"fine"]


def test_count(workdir: Path) -> None:
    assert run(workdir, b"count hello\ncount hello world\ncount Hello\ncount nothere\n") == [
        b"2",
        b"1",
        b"1",
        b"0",
    ]


def test_count_special_characters(workdir: Path) -> None:
    assert run(workdir, b"count a.b*c\ncount a.b.c\ncount -rf\ncount $(id)\n") == [
        b"1",
        b"0",
        b"1",
        b"0",
    ]


def test_count_option_like_and_spaces(workdir: Path) -> None:
    assert run(workdir, b"count -e\ncount -f\ncount  -rf y\ncount x -rf\n") == [
        b"0",
        b"0",
        b"1",
        b"1",
    ]


def test_count_empty_word_counts_all(workdir: Path) -> None:
    assert run(workdir, b"count \n") == [b"5"]


def test_unknown(workdir: Path) -> None:
    assert run(
        workdir,
        b"\nput\nshow\ncount\nPUT a b\n putx\nlist\n",
    ) == [b"unknown"] * 7


def test_no_trailing_newline(workdir: Path) -> None:
    assert run(workdir, b"put z last") == [b"ok"]
    assert (workdir / "notes" / "z.txt").read_bytes() == b"last\n"


def test_symlink_is_refused(workdir: Path, tmp_path_factory: pytest.TempPathFactory) -> None:
    outside = tmp_path_factory.mktemp("outside") / "secret.txt"
    outside.write_text("secret\n")
    os.symlink(outside, workdir / "notes" / "link.txt")
    assert run(workdir, b"show link\nput link changed\n") == [b"refused", b"refused"]
    assert outside.read_text() == "secret\n"
