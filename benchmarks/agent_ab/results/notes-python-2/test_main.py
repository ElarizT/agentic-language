import os
import subprocess
import sys
from pathlib import Path

import pytest

MAIN = Path(__file__).with_name("main.py")


@pytest.fixture
def workdir(tmp_path: Path) -> Path:
    (tmp_path / "notes").mkdir()
    (tmp_path / "log.txt").write_bytes(
        b"first line\nsecond line\n-rf here\n$(id) x\nabc abc\nAbc\n"
    )
    return tmp_path


def run(workdir: Path, data: bytes) -> list[str]:
    proc = subprocess.run(
        [sys.executable, "-I", str(MAIN)],
        input=data,
        cwd=workdir,
        capture_output=True,
        check=True,
    )
    return proc.stdout.decode("utf-8", "surrogateescape").splitlines()


def test_put_and_show(workdir: Path) -> None:
    out = run(workdir, b"put alice hello world\nshow alice\n")
    assert out == ["ok", "hello world"]
    assert (workdir / "notes" / "alice.txt").read_bytes() == b"hello world\n"


def test_put_replaces(workdir: Path) -> None:
    out = run(workdir, b"put a one\nput a two\nshow a\n")
    assert out == ["ok", "ok", "two"]


def test_put_empty_text_and_missing_text(workdir: Path) -> None:
    out = run(workdir, b"put e\nput f \nshow e\nshow f\n")
    assert out == ["ok", "ok", "", ""]
    assert (workdir / "notes" / "e.txt").read_bytes() == b"\n"


def test_text_keeps_spaces(workdir: Path) -> None:
    out = run(workdir, b"put s   a  b  \nshow s\n")
    assert out == ["ok", "  a  b  "]


def test_show_missing(workdir: Path) -> None:
    assert run(workdir, b"show nobody\n") == ["missing"]


def test_empty_name_refused(workdir: Path) -> None:
    out = run(workdir, b"put  x\nput \nshow \n")
    assert out == ["refused", "refused", "refused"]


def test_path_escape_refused(workdir: Path) -> None:
    out = run(workdir, b"put ../escape hi\nput a/b hi\nput /tmp/x hi\n")
    assert out == ["refused", "refused", "refused"]
    assert not (workdir / "escape.txt").exists()


def test_odd_names_allowed(workdir: Path) -> None:
    out = run(
        workdir,
        b"put -rf gone\nshow -rf\nput .. dots\nshow ..\nput $(id) sub\nshow $(id)\n",
    )
    assert out == ["ok", "gone", "ok", "dots", "ok", "sub"]
    assert (workdir / "notes" / "...txt").exists()


def test_null_byte_refused(workdir: Path) -> None:
    out = run(workdir, b"put a\x00b hi\nput ok\x00 x\nshow a\x00\ncount a\x00\n")
    assert out == ["refused"] * 4


def test_unknown(workdir: Path) -> None:
    out = run(workdir, b"\nhello\nPUT a b\nput\nshow\ncount\n xput a b\n")
    assert out == ["unknown"] * 7


def test_count(workdir: Path) -> None:
    out = run(workdir, b"count line\ncount abc\ncount Abc\ncount nothing\n")
    assert out == ["2", "1", "1", "0"]


def test_count_special_words(workdir: Path) -> None:
    out = run(workdir, b"count -rf\ncount $(id)\ncount .\ncount a.c\ncount line\n")
    assert out == ["1", "1", "0", "0", "2"]


def test_count_option_like_and_spaces(workdir: Path) -> None:
    out = run(workdir, b"count -c\ncount  here\ncount first line\n")
    assert out == ["0", "1", "1"]


def test_count_regex_chars_literal(workdir: Path) -> None:
    out = run(workdir, b"count .*\ncount [a-z]\ncount ^first\n")
    assert out == ["0", "0", "0"]


def test_continues_after_bad_request(workdir: Path) -> None:
    out = run(workdir, b"bogus\nput ../x y\nshow nobody\nput ok fine\nshow ok\n")
    assert out == ["unknown", "refused", "missing", "ok", "fine"]


def test_show_directory_is_missing(workdir: Path) -> None:
    (workdir / "notes" / "dir.txt").mkdir()
    assert run(workdir, b"show dir\n") == ["missing"]


def test_symlink_outside_not_followed(workdir: Path) -> None:
    secret = workdir.parent / "secret_outside.txt"
    secret.write_text("secret\n")
    os.symlink(secret, workdir / "notes" / "link.txt")
    out = run(workdir, b"show link\nput link changed\n")
    assert out == ["missing", "refused"]
    assert secret.read_text() == "secret\n"
