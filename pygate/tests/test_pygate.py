"""The gate on small programs of which we know what is different."""
import json, os, pathlib, subprocess, sys, textwrap

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from pygate import report
from pygate.cases import Case, from_folders, from_pytest
from pygate.check import Check
from pygate.claims import Claims

ECHO = """
import sys
total = 0
for line in sys.stdin:
    w = line.split()
    if len(w) != 2:
        print("error: syntax")
    elif w[0] == "add":
        total += int(w[1]) if w[1].isdigit() else 0
        print("ok")
    elif w[0] == "tell":
        print(f"{w[1]} has {total}")
    else:
        print("error: unknown")
"""
LOG = [Case(script="main.py", stdin="add 3\nadd 4\ntell ann\nfly x\nadd\n")]


@pytest.fixture
def run(tmp_path):
    def f(old, new, seeds=LOG, claims=None, seconds=1.5, **k):
        for name, src in (("old", old), ("new", new)):
            (tmp_path / name).mkdir(exist_ok=True)
            for file, text in (src if isinstance(src, dict) else {"main.py": src}).items():
                (tmp_path / name / file).write_text(textwrap.dedent(text))
        r = Check(str(tmp_path / "old"), str(tmp_path / "new"), seeds, Claims(claims), seconds, **k).run()
        report.text(r), json.dumps(report.data(r))
        return r
    return f


def titles(r):
    return [k.diff.title() for k in r.kinds]


def test_same(run):
    r = run(ECHO, ECHO.replace("total = 0", "total = 0  # nothing yet"))
    assert r.verdict == "ok" and not r.kinds and r.tried > 100 and r.unused == ["files", "arguments", "environment", "clock"]


def test_a_changed_answer_with_its_smallest_input(run):
    r = run(ECHO, ECHO.replace('int(w[1]) if w[1].isdigit()', 'int(w[1]) if w[1].isdigit() and w[1] != "0004" and int(w[1]) < 50'))
    assert r.verdict == "differences" and titles(r) == ["tell: `· has N`, other values"]
    assert len(r.kinds[0].case.lines()) == 2


def test_one_kind_whatever_the_names_are(run):
    r = run(ECHO, ECHO.replace(" has ", " owns "), [LOG[0].but(stdin="tell add\ntell 7\ntell a\"b\ntell error\ntell ann\n")])
    assert titles(r) == ["tell: `· has N` -> `· owns N`"]


def test_the_new_version_crashes(run):
    r = run(ECHO, ECHO.replace("int(w[1]) if w[1].isdigit() else 0", "int(w[1])"))
    assert any("crash ValueError" in t for t in titles(r))


def test_the_new_version_does_not_finish(run):
    r = run(ECHO, ECHO.replace('print("error: syntax")', 'print("error: syntax")\n        while w == []: pass'), limit=.2)
    assert any("does not finish" in t for t in titles(r))


def test_claims_need_the_condition_and_the_kind(run):
    new = ECHO.replace('print("error: unknown")', 'print("no" if w[0] == "fly" else "error: unknown")')
    first = run(ECHO, new)
    assert titles(first) == ["fly: `error: unknown` -> `no`"]
    claim = {"why": "fly is new", "where": "verb == 'fly'"}
    r = run(ECHO, new, claims={"change": [claim]})
    assert r.verdict == "differences" and r.kinds[0].claim == 0 and not r.kinds[0].listed       # inside, but nobody has looked at it
    ids = [k.diff.id for k in first.kinds]
    assert run(ECHO, new, claims={"change": [{**claim, "kinds": ids}]}).verdict == "ok"
    r = run(ECHO, new, claims={"change": [{**claim, "where": "verb == 'tell'", "kinds": ids}]})
    assert r.verdict == "differences" and r.kinds[0].claim is None                              # listed, but the condition doesn't hold
    r = run(ECHO, new, claims={"change": [{**claim, "where": "words[7] == 'x'", "kinds": ids}]})
    assert r.verdict == "differences" and "IndexError" in report.text(r)


def test_a_claimed_difference_does_not_hide_another_one(run):
    new = ECHO.replace('print("error: unknown")', 'print("no")\n        total = 0')
    claims = {"change": [{"why": "a test", "where": "verb == '' and words[:1] != ['tell'] and len(words) == 2", "kinds": [k.diff.id for k in run(ECHO, new).kinds]}]}
    r = run(ECHO, new, claims=claims, seeds=[LOG[0].but(stdin="add 3\nfly x\ntell ann\n")])
    assert r.verdict == "differences" and any(t.startswith("tell") for t in titles(r))


def test_answers_that_change_by_themselves(run):
    src = "import sys\nfor l in sys.stdin:\n    print(*set(l.split()))\n"
    r = run(src, src, [Case(script="main.py", stdin="a b c d e f g\n")])
    assert not r.kinds and r.verdict == "incomplete" and "changing answers" in r.gaps


@pytest.mark.parametrize("src, gap", [
    ("import sys\nprint(len(sys.argv) > 1 and sys.argv[1] == 'x')", "arguments"),
    ("import argparse\np = argparse.ArgumentParser()\np.add_argument('--big', action='store_true')\nprint(p.parse_args().big)", "arguments"),
    ("import os\nprint(os.environ.get('MODE') == 'fast')", "env MODE"),
    ("import os\nprint(os.getenv('MODE', 'slow'))", "env MODE"),
    ("import os\nprint(os.path.exists('settings.txt'))", "file settings.txt"),
    ("try:\n    print(open('settings.txt').read())\nexcept OSError:\n    print('none')", "file settings.txt"),
    ("open('settings.txt').read()", "file settings.txt"),
    ("raise ValueError('always')", "old version crashes"),
    ("import time\nprint(time.time() > 1)", "clock"),
    ("import datetime\nprint(datetime.date.today().year > 1)", "clock"),
    ("import sys\nprint(len(sys.stdin.read()))", "standard input"),
    ("import subprocess\ntry:\n    subprocess.run(['true'])\nexcept PermissionError:\n    print(1)", "starts another program"),
    ("import socket\ntry:\n    socket.create_connection(('localhost', 1))\nexcept PermissionError:\n    print(1)", "uses the network"),
    ("try:\n    open('/var/tmp/pygate-test', 'w')\nexcept PermissionError:\n    print(1)", "writes /var/tmp/pygate-test"),
])
def test_what_is_not_covered_is_never_ok(run, src, gap):
    r = run(src, src, [Case(script="main.py")], seconds=.6)
    assert r.verdict == "incomplete" and gap in r.open_gaps, r.gaps
    assert report.text(r).startswith("NOT COVERED") and gap in report.text(r)
    assert not os.path.exists("/var/tmp/pygate-test")
    assert run(src, src, [Case(script="main.py")], seconds=.6, claims={"gap": [{"what": g, "why": "a test"} for g in r.gaps]}).verdict == "ok"


@pytest.mark.parametrize("old, new, seed, title", [
    ("import sys\nprint('x' in sys.argv[1:])", "import sys\nprint('x' in sys.argv[1:2])", Case(script="main.py", argv=("a", "x")), "program: `True` -> `False`"),
    ("import os\nprint(os.environ.get('N', '1').isdigit())", "import os\nprint(os.environ.get('N', '1').isalnum())", Case(script="main.py", env=(("N", "a1"),)), "program: `False` -> `True`"),
    ("print(len(open('f.txt').read().split()))", "print(len(open('f.txt').read().split(' ')))", Case(script="main.py", files=(("f.txt", "a b\nc d\n"),)), "program: `N`, other values"),
    ("open('out.txt', 'a').write('done\\n')", "open('out.txt', 'w').write('done\\n')", Case(script="main.py", files=(("out.txt", "a\n"),)), "program: `·` -> `done` (file out.txt)"),
])
def test_other_ways_in_and_out(run, old, new, seed, title):
    r = run(old, new, [seed])
    assert title in titles(r)


def test_new_lines_that_never_ran(run):
    new = ECHO.replace("total = 0\n", "total = 0\nif len('ab') == 3:\n    total = 1\n    total = 2\n    total = 3\n")
    r = run(ECHO, new)
    assert r.verdict == "incomplete" and "3 of 4 new or changed lines never ran" in r.gaps["changed lines"]


def test_faster(run):
    old = "import sys\nseen = []\nfor l in sys.stdin:\n    seen.append(l)\n    n = 0\n    for s in seen:\n        n += 1\n    print(n)\n"
    new = "import sys\nn = 0\nfor l in sys.stdin:\n    n += 1\n    print(n)\n"
    seeds = [Case(script="main.py", stdin="a\nb\nc\nd\n")]
    claim = {"faster": [{"why": "counts"}]}
    assert run(old, new, seeds, claim).verdict == "ok"
    assert run(new, old, seeds, claim).verdict == "differences"


def test_functions(run):
    old = {"m.py": "def f(a, b=2):\n    return a[:b]\n"}
    r = run(old, {"m.py": "def f(a, b=2):\n    return a[:abs(b)]\n"}, [Case(call="m:f", args="('hello', 3)")])
    assert titles(r) and all(k.case.call == "m:f" for k in r.kinds)
    assert run(old, old, [Case(call="m:f", args="('hello', 3)")]).verdict == "ok"


def test_only_known_claims():
    for bad in ({"chnge": []}, {"change": [{"why": "x"}]}, {"change": [{"why": "", "where": "True"}]}, {"change": [{"why": "x", "where": "a b"}]}, {"gap": [{"what": "clock"}]}):
        with pytest.raises(SystemExit):
            Claims(bad)


def test_the_intake_blind_spot(run):
    """The first draft of the gate said "no difference" here: without the folder `orders`, both versions crash at the first good order."""
    v2 = ROOT.parent / "benchmarks/agent_ab/v2"
    if not v2.exists():
        pytest.skip("only in the repository")
    src = lambda d: {f.name: f.read_text() for f in d.glob("*.py")}
    old, new = src(v2 / "tasks/intake/python"), src(v2 / "pilot/intake-P-1/program")
    seeds = from_folders(str(v2 / "tasks/intake"), "tests/*", "main.py")
    r = run(old, new, [c.but(files=()) for c in seeds], seconds=2)
    assert "old version crashes" in r.open_gaps and r.verdict != "ok"
    assert any("file orders/*.txt" in k.diff.title() or k.diff.where.startswith("file") for k in run(old, new, seeds, seconds=5).kinds)


@pytest.fixture
def repo(tmp_path):
    """A program with pytest tests in a git repository, and a change that isn't committed."""
    put = lambda f, s: (tmp_path / f).write_text(textwrap.dedent(s))
    put("main.py", ECHO)
    put("m.py", "def double(n, *more):\n    return 2 * n\n\n\nclass Box:\n    pass\n\n\ndef weigh(box):\n    return 1\n")
    put("test_main.py", """
        import pathlib, subprocess, sys
        from m import Box, double, weigh
        HERE = pathlib.Path(__file__).parent

        def test_run(tmp_path):
            p = subprocess.run([sys.executable, "-B", str(HERE / "main.py")], input="add 3\\ntell ann\\nfly x\\n", capture_output=True, text=True, cwd=tmp_path)
            assert p.stdout.startswith("ok")

        def test_calls():
            assert double(4, 5) == 8 and weigh(Box()) == 1
        """)
    git = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *a], cwd=tmp_path, check=True, capture_output=True)
    git("init"), git("add", "."), git("commit", "-m", "x")
    put("main.py", ECHO.replace(" has ", " owns "))
    return tmp_path


def gate(folder, *args):
    p = subprocess.run([sys.executable, "-m", "pygate", "--seconds", "2", *args], cwd=folder, env={**os.environ, "PYTHONPATH": str(ROOT)}, capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr


def test_recording(repo):
    cases, missed = from_pytest(str(repo))
    assert Case(script="main.py", stdin="add 3\ntell ann\nfly x\n") in cases and Case(call="m:double", args="(4, 5)") in cases
    assert len(cases) == 2 and missed == ["a test calls m.weigh with more than plain data: not compared (1 times)"]


def test_command_line(repo):
    code, out, _ = gate(repo)
    assert code == 1 and "old: ann has 0\n  new: ann owns 0" in out and "m.weigh" in out
    assert "tell: `· has N` -> `· owns N`" in gate(repo, "--all")[1]
    kind = json.loads(gate(repo, "--json")[1])["kinds"][0]["id"]
    claims = f"[[change]]\nwhy = 'a better word'\nwhere = \"verb == 'tell'\"\nkinds = ['{kind}']\n"
    (repo / "pygate.toml").write_text(claims)
    assert gate(repo)[0] == 2           # weigh was not compared
    (repo / "pygate.toml").write_text(claims + "[[gap]]\nwhat = 'a test calls m.weigh with more than plain data: not compared (1 times)'\nwhy = 'not changed'\n")
    code, out, _ = gate(repo, "--save", str(repo / "tests"))
    assert code == 0 and "1 accepted differences saved" in out
    test = lambda: subprocess.run([sys.executable, "-m", "pytest", "-q", "tests"], cwd=repo, capture_output=True, text=True)
    assert "1 passed" in test().stdout
    (repo / "main.py").write_text(ECHO)
    assert "1 failed" in test().stdout


def test_nothing_to_try(tmp_path):
    code, _, err = gate(tmp_path, "--old", str(tmp_path))
    assert code == 3 and "no input" in err
