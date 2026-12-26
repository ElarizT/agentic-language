"""Compares the program in this folder with an older version of it, on many inputs made from its tests.

usage: python3 -m pygate [--old REVISION|FOLDER] [--new FOLDER] [--run main.py --cases 'tests/*'] [--pytest]
                         [--claims pygate.toml] [--seconds 10] [--seed 1] [--first] [--all] [--json] [--save FOLDER]

Shows a small example for each command that answers differently, or with --all each kind of difference. Repair the program, or say in pygate.toml that the
difference is wanted. The exit code is 0 if every difference is claimed, 1 if one isn't, 2 if none is left but
something could not be compared, 3 if nothing could be tried.
"""
import argparse, glob, json, os, subprocess, sys, tempfile

from . import cases, report
from .check import Check
from .claims import Claims


def old_version(folder, revision, to):
    """The folder as it is in git at this revision."""
    git = lambda *a, **k: subprocess.run(["git", "-C", folder, *a], capture_output=True, **k)
    at = git("rev-parse", "--show-prefix")
    if at.returncode:
        raise SystemExit(f"pygate: {folder} is not in a git repository. Name the folder of the old version with --old")
    got = git("archive", f"{revision}:{at.stdout.decode().strip()}")
    if got.returncode:
        raise SystemExit(f"pygate: git has no version {revision} of {folder}: {got.stderr.decode().strip()}")
    subprocess.run(["tar", "-x", "-C", to], input=got.stdout, check=True)


def save(r, folder, new):
    """The accepted differences as normal tests: each example with what the new version does."""
    from .check import Worker
    kept = [k.case for k in r.kinds if k.fine and k.case.script]
    with tempfile.TemporaryDirectory(prefix="pygate-") as d:
        w = Worker(new, d, "new", 0)
        out = []
        for c in kept:
            w.ask(c.ask(10))
            a = w.answer()
            out.append({"script": c.script, "stdin": c.stdin, "argv": c.argv, "env": dict(c.env), "files": dict(c.files), "prints": "".join(t for _, t in a["parts"]), "fails": a["end"] != "ok", "leaves": a["files"]})
        w.close()
    os.makedirs(folder, exist_ok=True)
    with open(f"{folder}/accepted.json", "w") as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
    up = os.path.relpath(new, folder)
    with open(f"{folder}/test_accepted.py", "w") as f:
        f.write(f'''"""Differences that were accepted, as tests. Written by pygate."""
import json, os, pathlib, subprocess, sys
import pytest

HERE = pathlib.Path(__file__).parent


@pytest.mark.parametrize("case", json.loads((HERE / "accepted.json").read_text()), ids=lambda c: c["stdin"][-30:])
def test_accepted(case, tmp_path):
    for f, text in case["files"].items():
        (tmp_path / f).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / f).mkdir(exist_ok=True) if f.endswith("/") else (tmp_path / f).write_text(text, newline="")
    p = subprocess.run([sys.executable, "-X", "utf8", HERE / "{up}" / case["script"], *case["argv"]], input=case["stdin"].encode(), capture_output=True, cwd=tmp_path, env={{**os.environ, **case["env"]}})
    assert p.stdout.decode() == case["prints"] and (p.returncode != 0) == case["fails"]
    for f, text in case["leaves"].items():
        assert (tmp_path / f).read_bytes().decode() == text if text is not None and not f.endswith("/") else (tmp_path / f).exists() == (text is not None)
''')
    return len(kept)


def main():
    p = argparse.ArgumentParser(prog="pygate", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--old", default="HEAD")
    p.add_argument("--new", default=".")
    p.add_argument("--run")
    p.add_argument("--cases", action="append")
    p.add_argument("--pytest", action="store_true")
    p.add_argument("--claims")
    p.add_argument("--seconds", type=float, default=10)
    p.add_argument("--limit", type=float, default=2, help="seconds for one run")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--first", action="store_true", help="stop at the first difference that is not claimed")
    p.add_argument("--all", action="store_true", help="show every kind, not one for each command")
    p.add_argument("--json", action="store_true")
    p.add_argument("--save")
    a = p.parse_args()
    new = os.path.abspath(a.new)
    file = a.claims or f"{new}/pygate.toml"
    claims = Claims.load(file) if a.claims or os.path.exists(file) else Claims()
    run, patterns = a.run or claims.run, a.cases or claims.cases
    seeds, missed = [], []
    if run:
        seeds += [c for pat in patterns or ["tests/*"] for c in cases.from_folders(new, pat, run)]
    if a.pytest or claims.pytest or not seeds and glob.glob(f"{new}/**/test_*.py", recursive=True):
        got, missed = cases.from_pytest(new)
        seeds += got
    with tempfile.TemporaryDirectory(prefix="pygate-old-") as d:
        old = a.old if os.path.isdir(a.old) else d
        if old == d:
            old_version(new, a.old, d)
        r = Check(old, new, seeds, claims, a.seconds, a.seed, a.limit, (lambda k: not k.fine) if a.first else None, missed, bool(a.save)).run()
    sys.stdout.reconfigure(errors="backslashreplace")
    print(json.dumps(report.data(r), indent=1, ensure_ascii=False) if a.json else (report.text if a.all else report.brief)(r) + ("" if a.all or r.verdict == "ok" else "\n--all shows every kind"))
    if a.save:
        print(f"\n{save(r, a.save, new)} accepted differences saved in {a.save}")
    sys.exit({"ok": 0, "differences": 1, "incomplete": 2}[r.verdict])


if __name__ == "__main__":
    try:
        main()
    except SystemExit as e:
        if isinstance(e.code, str):
            print(e.code, file=sys.stderr)
            sys.exit(3)
        raise
