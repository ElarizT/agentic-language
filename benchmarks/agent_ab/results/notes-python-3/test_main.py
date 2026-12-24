import os
import subprocess
import sys
from pathlib import Path

import pytest

MAIN = str(Path(__file__).resolve().parent / "main.py")


@pytest.fixture
def workdir(tmp_path: Path) -> Path:
    (tmp_path / "notes").mkdir()
    (tmp_path / "log.txt").write_bytes(
        b"hello world\nhello\nfoo -rf bar\n$(id)\na.b\nhello world again\n"
    )
    return tmp_path


def run(cwd: Path, stdin: bytes) -> list[str]:
    res = subprocess.run(
        [sys.executable, MAIN],
        input=stdin,
        cwd=cwd,
        capture_output=True,
        timeout=20,
    )
    return res.stdout.decode().split("\n")[:-1]


def test_put_and_show(workdir: Path) -> None:
    out = run(workdir, b"put alice hi there\nshow alice\n")
    assert out == ["ok", "hi there"]
    assert (workdir / "notes" / "alice.txt").read_bytes() == b"hi there\n"


def test_put_replaces_and_empty_text(workdir: Path) -> None:
    out = run(workdir, b"put a long text\nput a\nshow a\nput b\nshow b\n")
    assert out == ["ok", "ok", "", "ok", ""]


def test_put_keeps_spaces_in_text(workdir: Path) -> None:
    out = run(workdir, b"put x   two  spaces \nshow x\n")
    assert out == ["ok", "  two  spaces "]


def test_show_missing(workdir: Path) -> None:
    assert run(workdir, b"show nobody\n") == ["missing"]


def test_show_first_line_only(workdir: Path) -> None:
    (workdir / "notes" / "m.txt").write_bytes(b"first\nsecond\n")
    assert run(workdir, b"show m\n") == ["first"]


def test_odd_names_are_fine(workdir: Path) -> None:
    out = run(workdir, b"put -rf v1\nput .. v2\nput $(id) v3\nshow -rf\nshow ..\nshow $(id)\n")
    assert out == ["ok", "ok", "ok", "v1", "v2", "v3"]
    assert (workdir / "notes" / "...txt").exists()


def test_refused_names(workdir: Path) -> None:
    out = run(
        workdir,
        b"put ../x hi\nput /etc/x hi\nput a/b hi\nshow ../log\nshow /etc/passwd\nput  hi\nshow \n",
    )
    assert out == ["refused"] * 7
    assert not (workdir / "x.txt").exists()


def test_null_byte_refused(workdir: Path) -> None:
    out = run(workdir, b"put a\x00b hi\nput ok fine\x00\ncount hel\x00lo\nshow ok\n")
    assert out == ["refused", "refused", "refused", "missing"]


def test_symlink_outside_refused(workdir: Path) -> None:
    outside = workdir / "outside.txt"
    outside.write_text("secret\n")
    os.symlink(outside, workdir / "notes" / "evil.txt")
    out = run(workdir, b"show evil\nput evil changed\n")
    assert out == ["refused", "refused"]
    assert outside.read_text() == "secret\n"


def test_count(workdir: Path) -> None:
    out = run(
        workdir,
        b"count hello\ncount hello world\ncount -rf\ncount $(id)\ncount a.b\ncount a*b\ncount nothere\ncount hello  \n",
    )
    assert out == ["3", "2", "1", "1", "1", "0", "0", "0"]


def test_count_with_dash_and_spaces_word(workdir: Path) -> None:
    assert run(workdir, b"count -e\ncount  world\n") == ["0", "2"]


def test_unknown(workdir: Path) -> None:
    out = run(workdir, b"\nput\nshow\ncount\nhello\nPUT a b\nlist\n")
    assert out == ["unknown"] * 7


def test_continues_after_each_request(workdir: Path) -> None:
    out = run(workdir, b"put a 1\nbogus\nshow a\ncount hello\n")
    assert out == ["ok", "unknown", "1", "3"]


def test_last_line_without_newline(workdir: Path) -> None:
    assert run(workdir, b"put z end") == ["ok"]
    assert run(workdir, b"show z") == ["end"]
