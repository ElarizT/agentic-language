import datetime
import re
import subprocess
import sys
import tempfile

from hypothesis import given, settings, strategies as st

from fields import Refused, split
from legacy import date_old, item_old, split_old
from order import date, item

SAFE = st.text(alphabet='ab,"" .-0123456789\t', max_size=14)
ANY = st.text(max_size=40)

FIELD = r'(?:"(?:[^"]|"")*"|[^",]*)'
LINE = FIELD + "(?:," + FIELD + ")*"
FIELD_RE = re.compile(FIELD, re.S)


def oracle(line: str) -> list[str] | None:
    """None if the line has a quote error, otherwise its fields."""
    if not re.fullmatch(LINE, line, re.S):
        return None
    out, pos = [], 0
    while True:
        m = FIELD_RE.match(line, pos)
        assert m is not None
        raw = m.group(0)
        out.append(raw[1:-1].replace('""', '"') if raw.startswith('"') else raw)
        pos = m.end()
        if pos >= len(line):
            return out
        pos += 1


def run_split(line: str) -> list[str] | None:
    try:
        return split(line)
    except Refused as e:
        assert str(e) == "quote"
        return None


@settings(max_examples=5000, deadline=None)
@given(SAFE)
def test_split_matches_oracle(line):
    assert run_split(line) == oracle(line)


@settings(max_examples=3000, deadline=None)
@given(ANY)
def test_split_matches_oracle_any(line):
    assert run_split(line) == oracle(line)


@settings(max_examples=3000, deadline=None)
@given(st.text(alphabet='ab,. -0123456789', max_size=30))
def test_split_same_as_old_without_quotes(line):
    assert split(line) == split_old(line)


def test_examples():
    assert split('a,"b,c",d') == ["a", "b,c", "d"]
    assert split('"a""b"') == ['a"b']
    assert split('""') == [""]
    assert split('""""') == ['"']
    assert split("") == [""]
    assert split("a,") == ["a", ""]
    for bad in ['a"', '"a"b', '"a', '"a""', '"a" ,b', '"', 'a,"b', '"a"x,b']:
        try:
            split(bad)
        except Refused as e:
            assert str(e) == "quote", bad
        else:
            raise AssertionError(bad)


@settings(max_examples=3000, deadline=None)
@given(ANY)
def test_item_same_as_old_when_plain(text):
    if 0 < len(text) <= 30 and not any(c in "\n\r\v\f\x1c\x1d\x1e\x85\u2028\u2029" for c in text) and text.encode("utf-8", "strict") and True:
        assert item(text) == item_old(text)
    else:
        try:
            item(text)
        except Refused as e:
            assert str(e) == "item"
        else:
            raise AssertionError(repr(text))


@settings(max_examples=3000, deadline=None)
@given(st.dates(min_value=datetime.date(1900, 1, 1), max_value=datetime.date(2100, 12, 31)))
def test_dates(d):
    iso = d.isoformat()
    dotted = d.strftime("%d.%m.%Y")
    if d.year >= 2000:
        assert date(iso) == iso == date_old(iso)
        assert date(dotted) == iso
    else:
        for t in (iso, dotted):
            try:
                date(t)
            except Refused as e:
                assert str(e) == "date"
            else:
                raise AssertionError(t)


@settings(max_examples=3000, deadline=None)
@given(st.text(alphabet="0123456789-.x", max_size=12))
def test_date_random(text):
    def ok():
        for fmt, sep in (("%Y-%m-%d", "-"), ("%d.%m.%Y", ".")):
            if len(text) == 10 and text.count(sep) == 2 and all(p.isascii() and p.isdigit() for p in text.split(sep)):
                try:
                    dt = datetime.datetime.strptime(text, fmt)
                except ValueError:
                    continue
                if dt.year >= 2000 and text.split(sep)[0 if sep == "-" else 2].__len__() == (4 if sep == "-" else 4):
                    return dt.strftime("%Y-%m-%d")
        return None
    expected = ok()
    try:
        got = date(text)
    except Refused as e:
        assert str(e) == "date" and expected is None, text
    else:
        assert got == expected, text


def test_end_to_end():
    lines = [
        'ann,"cups, big",2,"13.02.2024"',
        'ann,"x""y",2,2024-02-29',
        'ann,"a,b,c",2,2024-02-29,extra',
        'ann,tea,2,"2024-02-29"x',
        'ann,"' + "a" * 30 + '",1,2024-01-01',
        'ann,"' + "a" * 31 + '",1,2024-01-01',
        'ann,te\ra,1,2024-01-01',
        'ann,"tea\r",1,2024-01-01',
        'ann,tea,1,29.02.2023',
        'ann,tea,1,29.02.2024',
        'ann,tea,1,"1.2.2024"',
        "\xff,tea,1,2024-01-01",
        'ann,tea,1,2024-01-01\r',
    ]
    with tempfile.TemporaryDirectory() as d:
        import os
        os.mkdir(os.path.join(d, "orders"))
        r = subprocess.run([sys.executable, "/tmp/ab-run-x7iqd0e5/work/main.py"],
                           input="\n".join(lines).encode("utf-8", "surrogateescape") + b"\n",
                           cwd=d, capture_output=True, timeout=60)
        out = r.stdout.decode()
        assert out.splitlines() == [
            "ok", "ok", "error: fields", "error: quote", "ok", "error: item",
            "error: item", "error: item", "error: date", "ok", "error: date",
            "error: customer", "error: date", "4 stored, 9 refused",
        ], out
        stored = open(os.path.join(d, "orders", "ann.txt"), encoding="utf-8", newline="").read()
        assert stored == ("2024-02-13 2 cups, big\n2024-02-29 2 x\"y\n2024-01-01 1 " + "a" * 30 + "\n2024-02-29 1 tea\n"), repr(stored)
