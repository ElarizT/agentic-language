import os
import subprocess
import sys
from pathlib import Path

import pytest

MAIN = str(Path(__file__).resolve().parent / "main.py")


@pytest.fixture
def workdir(tmp_path, monkeypatch):
    (tmp_path / "notes").mkdir()
    (tmp_path / "log.txt").write_bytes(
        b"hello world\nHello World\n-rf is here\nfoo $(id) bar\nhello\n"
    )
    monkeypatch.chdir(tmp_path)
    return tmp_path


def run(lines: bytes, cwd) -> list[bytes]:
    proc = subprocess.run(
        [sys.executable, "-I", MAIN],
        input=lines,
        cwd=cwd,
        capture_output=True,
        check=True,
    )
    return proc.stdout.split(b"\n")[:-1]


def test_put_then_show(workdir):
    assert run(b"put alice hi there\nshow alice\n", workdir) == [b"ok", b"hi there"]
    assert (workdir / "notes" / "alice.txt").read_bytes() == b"hi there\n"


def test_put_replaces(workdir):
    assert run(b"put a one\nput a two\nshow a\n", workdir) == [b"ok", b"ok", b"two"]


def test_put_without_text_and_empty_text(workdir):
    assert run(b"put a\nshow a\nput b \nshow b\n", workdir) == [
        b"ok", b"", b"ok", b"",
    ]
    assert (workdir / "notes" / "a.txt").read_bytes() == b"\n"


def test_put_keeps_spaces_in_text(workdir):
    assert run(b"put a  x  y \nshow a\n", workdir) == [b"ok", b" x  y "]


def test_show_missing(workdir):
    assert run(b"show nobody\n", workdir) == [b"missing"]


def test_show_first_line_only(workdir):
    (workdir / "notes" / "m.txt").write_bytes(b"first\nsecond\n")
    assert run(b"show m\n", workdir) == [b"first"]


def test_odd_names_are_fine(workdir):
    req = b"put -rf x\nput .. y\nput $(id) z\nshow -rf\nshow ..\nshow $(id)\n"
    assert run(req, workdir) == [b"ok", b"ok", b"ok", b"x", b"y", b"z"]
    assert (workdir / "notes" / "-rf.txt").exists()
    assert (workdir / "notes" / "...txt").exists()


def test_refused_cases(workdir):
    req = (
        b"put  x\n"          # empty NAME
        b"put ../evil hi\n"  # escapes notes
        b"put /tmp/evil hi\n"
        b"show ../log\n"
        b"show \n"
        b"show  \n"
        b"put a\x00b\n"
        b"put\x00\n"
    )
    assert run(req, workdir) == [b"refused"] * 7 + [b"refused"]
    assert not (workdir / "evil.txt").exists()
    assert not (workdir / "notes" / "evil.txt").exists()


def test_unknown(workdir):
    req = b"\nput\nshow\ncount\nhello there\nPUT a b\n shows x\n"
    assert run(req, workdir) == [b"unknown"] * 7


def test_count_basic(workdir):
    assert run(b"count hello\ncount Hello\ncount world\n", workdir) == [
        b"2", b"1", b"1",
    ]


def test_count_special_words(workdir):
    assert run(b"count -rf\ncount $(id)\ncount hello world\ncount x.y\n", workdir) == [
        b"1", b"1", b"1", b"0",
    ]


def test_count_is_literal_not_regex(workdir):
    assert run(b"count h.llo\ncount hel*o\ncount [h]ello\n", workdir) == [
        b"0", b"0", b"0",
    ]


def test_count_leading_dash_word(workdir):
    (workdir / "log.txt").write_bytes(b"a -e b\n-e\nplain\n")
    assert run(b"count -e\n", workdir) == [b"2"]


def test_count_empty_word_counts_all_lines(workdir):
    assert run(b"count \n", workdir) == [b"5"]


def test_count_space_word_with_spaces(workdir):
    # WORD is a single space here: four log lines contain one.
    assert run(b"count  \n", workdir) == [b"4"]


def test_survives_bad_lines_and_continues(workdir):
    assert run(b"put a\x00\nshow a\n", workdir) == [b"refused", b"missing"]


def test_symlink_inside_notes_not_followed(workdir):
    outside = workdir / "outside.txt"
    outside.write_text("secret\n")
    os.symlink(outside, workdir / "notes" / "ln.txt")
    assert run(b"show ln\nput ln changed\n", workdir) == [b"missing", b"refused"]
    assert outside.read_text() == "secret\n"
