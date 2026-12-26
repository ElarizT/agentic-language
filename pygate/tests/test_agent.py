"""What agents use: line addresses, wants, and answers that are short."""
import re
import sys

import pytest
from test_pygate import ECHO, LOG, run

from pygate import report
from pygate.agent import Gate, No
from pygate.cases import Case
from pygate.check import places, spans

MANY = "import sys\nfor line in sys.stdin:\n    w = line.split()\n" + "".join(f"    if w and w[0] == 'c{i}': print({i}, len(w))\n" for i in range(10))


@pytest.fixture
def gate(tmp_path):
    (tmp_path / "work/tests/one").mkdir(parents=True)
    (tmp_path / "work/main.py").write_text(ECHO)
    (tmp_path / "work/tests/one/in").write_text("add 3\ntell ann\nfly x\n")
    (tmp_path / "work/tests/one/out").write_text("ok\nann has 3\nerror: unknown\n")
    return lambda: Gate(str(tmp_path / "work"), str(tmp_path / "state"), seconds=2, longer=3)


def test_a_missing_file_has_its_name(run):
    src = "import sys\nfor l in sys.stdin:\n    print(len(open('orders/' + l.strip() + '.txt').read()))\n"
    r = run(src, src, [Case(script="main.py", stdin="ann\n")])
    for said in (report.brief(r), report.text(r)):
        assert "No such file or directory: 'orders/ann.txt'" in said and "for example as tests/NAME/before/orders/ann.txt" in said and "file orders/*.txt" in said and said.count("reads") == 1
    r = run("print(open('prices.txt').read() if __import__('os').path.exists('prices.txt') else 1)", "print(1)", [Case(script="main.py")], seconds=.6)
    assert "tests/NAME/before/prices.txt" in report.brief(r)


def test_a_name_that_no_disk_takes(run):
    src = "import os\nprint(sorted(os.listdir('in')))\n"
    r = run(src, src, [Case(script="main.py", files=(("in/a.txt", "1"), ("in/" + "x" * 300, "2")))], seconds=.6)
    assert r.verdict == "ok" and r.tried >= 50, r.gaps


def test_brief(run):
    r = run(MANY, MANY.replace("len(w))", "len(w), 'words')"), [Case(script="main.py", stdin="".join(f"c{i} a\n" for i in range(10)))])
    said = report.brief(r)
    assert len(r.kinds) > 6 and said.count("old:") == 6 and "and in" in said and len(said) < 700 < len(report.text(r))


def test_narrow(run):
    new = ECHO.replace(" has ", " owns ")
    want = lambda where, *kinds, narrow=True: {"narrow": narrow, "change": [{"why": "a test", "where": where, "kinds": list(kinds)}]}
    log = [Case(script="main.py", stdin="add 3\nadd 4\ntell ann\nfly x\nadd 5\nadd 1\nadd 2\n")]
    assert run(ECHO, new, log, want("verb == 'tell'", narrow=False)).verdict == "differences"
    r = run(ECHO, new, log, want("verb == 'tell'"))
    assert r.verdict == "ok" and r.width[0] < 1 / 3
    r = run(ECHO, new, log, want("line"))
    assert r.verdict == "differences" and "covers more than a third" in report.brief(r)
    assert run(ECHO, new, log, want("line", *[k.diff.id for k in r.kinds])).verdict == "ok"
    # It doesn't hide what happens in another place.
    assert run(ECHO, new.replace("error: unknown", "error: what"), log, want("verb == 'tell'")).verdict == "differences"


def test_the_example_of_a_want_is_the_command_that_answers_differently(run):
    log = [Case(script="main.py", stdin="add 3\nadd 4\ntell ann\nadd 5\nadd 1\nadd 2\nadd 6\n")]
    for where, kinds in (("verb == 'tell'", []), ("line", []), ("line", "all")):
        want = lambda ids: {"narrow": True, "change": [{"why": "a test", "where": where, "kinds": ids}]}
        r = run(ECHO, ECHO.replace(" has ", " owns "), log, want([]))
        if kinds:
            r = run(ECHO, ECHO.replace(" has ", " owns "), log, want([k.diff.id for k in r.kinds]))
        shown = [l for l in report.brief(r).splitlines() if " -> " in l]
        assert shown and all(re.search(r"tell \S*: \S* ?has \d+ -> \S* ?owns \d+$", l) for l in shown), shown


def test_a_command_that_no_test_has(run):
    r = run(ECHO, ECHO, [Case(script="main.py", stdin="add 3\n")])
    assert r.unshown == ["tell"] and "In no test, so hardly compared: tell" in report.brief(r)


def test_addresses(gate):
    g = gate()
    assert g.do("show", ["main:8-9"])[0].splitlines() == ["main.py", '8     elif w[0] == "add":', "9         total += int(w[1]) if w[1].isdigit() else 0"]
    said = g.do("edit", [], '@main 12\n        who = w[1]\n        print(f"{who} owns {total}")\n@main 3+\nseen = 0\n@words new\nHELLO = "hello"\n')[0]
    assert said.startswith("Changed 3 places. New addresses: main.py:12-12a, 3a\n") or said.startswith("Changed 3 places. New addresses: main.py:3a, 12-12a\n")
    assert "Tests: 0 of 1 pass" in said and "tell: 1 kind" in said
    g.save()
    g = gate()
    assert g.rows("main.py")[11:15] == ['11     elif w[0] == "tell":', "12         who = w[1]", '12a         print(f"{who} owns {total}")', "13     else:"]
    g.do("edit", [], "@main 12-12a\n        print(1)\n")
    g.do("edit", [], "@main.py:12\n        x = 1\n        print(x)\n@main 3a\n")
    assert g.rows("main.py")[2:4] == ["3 total = 0", "4 for line in sys.stdin:"] and g.rows("main.py")[11:13] == ["12         x = 1", "12b         print(x)"]      # 12a was something else before


def test_lines_that_never_ran_have_addresses(gate):
    g = gate()
    said = g.do("edit", [], "@main 4+\n    if len(line) > 10 ** 7:\n        print(1)\n        print(2)\n")[0]
    assert "main.py:4b-4c" in said and "main.py:6" not in said
    r = g.compare(1)
    assert r.unreached == [("main.py", 6), ("main.py", 7)] and report.data(r)["unreached"] == ["main.py:4b", "main.py:4c"] and "main.py:4b-4c" in report.text(r)
    # And what is said can be asked for.
    assert g.do("show", ["main.py:4b-4c,", "8"])[0].splitlines() == ["main.py", "4b         print(1)", "4c         print(2)", "", "main.py", '8     elif w[0] == "add":']


def test_lists_of_places_are_short(gate):
    assert places([("a.py", "3-4"), ("a.py", "9"), ("b.py", "1")]) == "a.py:3-4, 9; b.py:1"
    assert spans([("a.py", n) for n in range(0, 60, 2)], most=3) == "a.py:0, 2, 4 and 27 more places"
    g = gate()
    g.do("edit", [], "@many new\n" + "x = 1\n" * 40)
    said = g.do("edit", [], "".join(f"@many {n}+\ny = 1\n" for n in range(1, 40)))[0].splitlines()[0]
    assert said == "Changed 39 places. New addresses: many.py:1a, 2a, 3a, 4a, 5a, 6a, 7a, 8a and 31 more places"
    # Lines that take the place of as many others keep the addresses that were just typed.
    assert g.do("edit", [], "@many 1-2\nz = 1\nz = 2\nz = 3\n@many 5\nz = 4\n")[0].splitlines()[0] == "Changed 2 places"


def test_edits_that_are_refused(gate, tmp_path):
    g = gate()
    for text, why in (("@main 12\nprint(\n", "would not compile"), ("@main 99\nx\n", "has no line 99"), ("@main 5-7\n@main 6+\n    x = 1\n", "same place"), ("@other 5\nx\n", "no file other"), ("x = 1\n", "first line has to say where"),
                      ("@main new\nx = 1\n", "there already"), ("@main 12 and\nx\n", "write @FILE"), ("@../x new\nx = 1\n", "not in this folder"), ("@main 9-8\nx\n", "comes after"), ("", "nothing to change")):
        with pytest.raises(No, match=why):
            g.do("edit", [], text)
    assert (tmp_path / "work/main.py").read_text() == ECHO


def test_lines_changed_by_hand_keep_their_address(gate, tmp_path):
    gate().save()
    (tmp_path / "work/main.py").write_text(ECHO.replace("total = 0\n", "total = 0\nseen = 1\n").replace("    w = line.split()\n", ""))
    g = gate()
    assert [r.split(" ")[0] for r in g.rows("main.py")[:7]] == ["1", "2", "3", "3a", "4", "6", "7"]
    assert "class" not in g.do("show", ["main"])[0]


def test_changed_before_the_first_call(gate, tmp_path):
    (tmp_path / "state").mkdir()
    (tmp_path / "work").rename(tmp_path / "state/old")
    (tmp_path / "work").mkdir()
    (tmp_path / "work/main.py").write_text(ECHO.replace("total = 0\n", "total = 0\nseen = 1\n").replace(" has ", " owns "))
    g = gate()
    assert [r.split(" ")[0] for r in g.rows("main.py")[2:5]] == ["3", "3a", "4"]
    assert "ann owns" in g.do("try", [], "tell ann\n")[0] and "old: ann has 0" in g.do("try", [], "tell ann\n")[0]


def test_a_decorator_is_no_address(gate, tmp_path):
    g = gate()
    g.do("edit", [], "@extra new\nimport functools\n@functools.lru_cache(None)\ndef f(x):\n    return x\n\n\nclass A:\n    def go(self):\n        return 1\n")
    assert g.do("show", ["f"])[0] == "extra.py\n2 @functools.lru_cache(None)\n3 def f(x):\n4     return x"
    assert g.do("show", ["A.go"])[0] == g.do("show", ["go"])[0] == "extra.py\n8     def go(self):\n9         return 1"


def test_the_way_to_ok(gate):
    g = gate()
    g.do("edit", [], '@main 12\n        print(f"{w[1]} owns {total}")\n@main 13+\n        if w[0] == "drop":\n            total = 0\n            continue\n')
    assert "drop" in g.do("try", [], "add 2\ndrop x\ntell ann\n")[0]
    assert g.do("try", [], "add 2\ndrop x\ntell ann\n")[0].splitlines()[-3:] == ["> tell ann", "old: ann has 2", "new: ann owns 0"]
    assert len(g.s["tries"]) == 1 and g.do("check", [])[1] == 1
    g.do("want", ["verb == 'tell'", "says owns"])
    said, _ = g.do("want", ["verb == 'drop'", "is new"])
    assert "Want 1 (" in said and "Want 2 (" in said and "OK" in said.splitlines()[0]
    assert g.do("want", [])[0] == "1. verb == 'tell'   says owns\n2. verb == 'drop'   is new"
    said, code = g.do("check", [])
    assert code == 0 and "Tests: 0 of 1 pass" in said
    assert g.do("unwant", ["1"])[0].startswith("1. verb == 'drop'") and g.do("check", [])[1] == 1
    assert "owns" in g.do("kinds", ["tell"])[0]
