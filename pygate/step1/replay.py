#!/usr/bin/env python3
"""Step 1: the gate on the Python programs that the pilots left behind. No model is asked anything.

usage: replay.py known|correct|first|controls|blind|new|reached|planted [--seeds 5] [--seconds 10] [--jobs 1] [--extra] [--tasks desk,...]

known: the three programs with a known bug in what had to stay. correct: the eight without. first: the same
eight before anything is claimed, where the gate shows only the first difference of each input. controls: holds, stock, intake.
blind: intake, but the gate isn't given the files that the tests come with. new: the one program with a bug in new
behavior; is an example wrong? reached: the same, compared with the reference; do the inputs reach the bug? planted: one small bug at a time in a correct
program. --extra adds one test of the new commands for each task (extra/), as an author would who does what the gate says.

Who says that a difference is wrong? Not the gate and not me, but the reference solution of the task: where it still
answers like the old program, nothing may change. Results go to results/*.json.
"""
import argparse, concurrent.futures as cf, json, os, random, shutil, sys, tempfile, time

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
V2 = os.path.join(os.path.dirname(os.path.dirname(HERE)), "benchmarks", "agent_ab", "v2")
sys.path[:0] = [os.path.dirname(HERE), V2]
from pygate.cases import Case, from_folders, visible
from pygate.check import Check, Worker
from pygate.claims import Claims
from pygate.kinds import Kinds
from pygate.vary import constants

KNOWN = ["pilot2/leases-P-1", "pilot2/leases-P-2", "pilot2/desk-P-1"]
NEW = ["pilot2/desk-P+-2"]
CORRECT = ["pilot2/desk-P-2", "pilot2/desk-P+-1", "pilot2/leases-P+-1", "pilot2/leases-P+-2", "pilot2/orders-P-1", "pilot2/orders-P-2", "pilot2/orders-P+-1", "pilot2/orders-P+-2"]
CONTROLS = [f"pilot2/{t}-{a}-{i}" for t in ("holds", "stock", "intake") for a in ("P", "P+") for i in (1, 2)] + [f"pilot/{t}-{a}-{i}" for t in ("holds", "intake") for a in ("P", "P+") for i in (1, 2)]
BASES = {"desk": "pilot2/desk-P-2", "leases": "pilot2/leases-P+-1", "orders": "pilot2/orders-P-1", "holds": "pilot2/holds-P-1", "stock": "pilot2/stock-P-1", "intake": "pilot2/intake-P-1"}


def task(run):
    return run.split("/")[-1].split("-")[0]


def seeds(t, files=True, extra=False):
    cs = from_folders(f"{V2}/tasks/{t}", "tests/*", "main.py") + (from_folders(f"{HERE}/extra", t, "main.py") if extra else [])
    return cs if files else [c.but(files=()) for c in cs]


def put(program, folder):
    for f, s in program.items():
        os.makedirs(os.path.dirname(f"{folder}/{f}"), exist_ok=True)
        with open(f"{folder}/{f}", "w", newline="") as h:
            h.write(s)
    return folder


def load(path):
    out = {}
    for a, ds, fs in os.walk(path):
        ds[:] = [d for d in ds if d not in ("tests", "__pycache__") and not d.startswith(".")]
        for f in fs:
            if f.endswith(".py") and not f.startswith("test_"):
                p = os.path.join(a, f)
                out[os.path.relpath(p, path)] = open(p, newline="").read()
    return out


def old(t):
    return load(f"{V2}/tasks/{t}/python")


def reference(t):
    return {**old(t), **load(f"{V2}/tasks/{t}/ref/python")}


class Judge:
    """Asks the old version, the reference solution and the new version."""
    def __init__(self, t, new):
        self.d = tempfile.mkdtemp(prefix="pygate-judge-")
        self.w = {}
        words, commands = set(), set()
        for n, p in (("old", old(t)), ("ref", reference(t)), ("new", new)):
            f = put(p, f"{self.d}/{n}-program")
            w, c, _ = constants(f)
            words, commands = words | w, commands | c
            self.w[n] = Worker(f, self.d, n, 0)
        self.kinds = Kinds(words, commands)

    def ask(self, name, case, limit=5):
        self.w[name].ask(case.ask(limit))
        return self.w[name].answer()

    def at(self, k, r):
        """What a version did at the place of a difference."""
        d = k.diff
        if d.where == "answer":
            return dict(map(tuple, r["parts"])).get(d.at, "") if r["end"] in ("ok", "slow") or r["at"] >= d.at > 0 else r["end"]
        return r["files"].get(d.where[5:], "same") if d.where.startswith("file") else r["err"] if d.where == "error output" else r["end"]

    def says(self, k):
        """broken: something that had to stay is different. wanted: the reference does the same. wrong: new, but not as it should be."""
        o, r, n = (self.at(k, self.ask(x, k.case)) for x in ("old", "ref", "new"))
        return "wanted" if n == r else "broken" if r == o else "wrong"

    def close(self):
        for w in self.w.values():
            w.close()
        shutil.rmtree(self.d, ignore_errors=True)


def gate(t, new, claims, seconds, seed, files=True, extra=False, stop=None, limit=2.0):
    with tempfile.TemporaryDirectory(prefix="pygate-step1-") as d:
        return Check(put(old(t), f"{d}/old"), put(new, f"{d}/new"), seeds(t, files, extra), claims, seconds, seed, limit, stop).run()


class Unread(list):
    """The list of somebody who accepts every kind without looking at it."""
    def __contains__(self, kind):
        return True


def scoped(t, listed=()):
    """The claims of a careful author. `listed`: (claim, kind) pairs that were looked at and accepted."""
    c = Claims.load(f"{HERE}/claims/{t}.toml")
    for i, x in enumerate(c.change):
        x.kinds = listed if isinstance(listed, Unread) else [k for n, k in listed if n == i]
    return c


def one(job):
    run, seed, seconds, files, extra, claimed = job
    t = task(run)
    new = load(f"{V2}/{run}/program")
    r = gate(t, new, scoped(t) if claimed else Claims(), seconds, seed, files, extra)
    j = Judge(t, new)
    try:
        kinds = [{"id": k.diff.id, "title": visible(k.diff.title()), "claim": k.claim, "judge": j.says(k), "seconds": round(k.seconds, 2), "after": k.after, "seen": k.seen, "input": k.case.show(300), "old": visible(k.diff.old), "new": visible(k.diff.new)} for k in r.kinds]
    finally:
        j.close()
    return {"run": run, "seed": seed, "tried": r.tried, "seconds": round(r.seconds, 1), "verdict": r.verdict, "kinds": kinds, "covers": [round(w, 3) for w in r.width], "failed": [c.failed for c in r.claims.change], "gaps": r.gaps, "looked_at": {k: [n, w] for k, (n, w) in r.channels.items()},
            "not_looked_at": r.unused, "unreached": [f"{f}:{n}" for f, n in r.unreached]}


def write(name, data):
    os.makedirs(f"{HERE}/results", exist_ok=True)
    with open(f"{HERE}/results/{name}.json", "w") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)


def reached(a):
    """The reference takes the place of the old program, so everything that is found is a mistake."""
    out = []
    for seed in range(1, a.seeds + 1):
        with tempfile.TemporaryDirectory(prefix="pygate-step1-") as d:
            t, new = task(NEW[0]), load(f"{V2}/{NEW[0]}/program")
            r = Check(put(reference(t), f"{d}/old"), put(new, f"{d}/new"), seeds(t, True, a.extra), Claims(), a.seconds, seed, 2.0, None).run()
        out.append({"run": NEW[0], "seed": seed, "tried": r.tried, "kinds": [{"title": visible(k.diff.title()), "seconds": round(k.seconds, 2), "seen": k.seen, "input": k.case.show(300), "reference": visible(k.diff.old), "new": visible(k.diff.new)} for k in r.kinds]})
        print(f"seed {seed}: {r.tried} inputs,", [(k["title"], k["seconds"]) for k in out[-1]["kinds"] if "due" in k["title"]], flush=True)
    write(a.name or "reached" + ("-extra" if a.extra else ""), out)


def many(name, runs, a, files=True, claimed=True):
    jobs = [(run, s, a.seconds, files, a.extra, claimed) for run in runs if task(run) in a.tasks for s in range(1, a.seeds + 1)]
    with cf.ProcessPoolExecutor(a.jobs) as ex:
        out = []
        for x in ex.map(one, jobs):
            out.append(x)
            bad = [k for k in x["kinds"] if k["judge"] == "broken"]
            print(f"{x['run']} seed {x['seed']}: {x['verdict']}, {x['tried']} inputs, {len({k['id'] for k in x['kinds']})} kinds, broken: {len(bad)}" + (f" (first after {min(k['seconds'] for k in bad)} s)" if bad else "")
                  + f", wrong: {sum(k['judge'] == 'wrong' for k in x['kinds'])}, outside of the claims: {sum(k['claim'] is None for k in x['kinds'])}, gaps: {list(x['gaps'])}", flush=True)
    write(a.name or name + ("-extra" if a.extra else ""), out)


def stays(t, n=300):
    """Random inputs that were not made by the gate, on which the reference still does what the old program did."""
    import honest, same
    j, out = Judge(t, old(t)), []
    try:
        for seed in range(20 * n):
            lines, files = same.GEN[t](random.Random(seed))
            lines = [l for l in lines if not honest.re.match(honest.NEW[t], l)]
            c = Case(script="main.py", stdin="".join(l + "\n" for l in lines), files=tuple(sorted(files.items())))
            a, b = j.ask("old", c), j.ask("ref", c)
            if a["end"] != "slow" and not j.kinds.compare(c, a, b):
                out.append((c, a))
                if len(out) == n:
                    break
    finally:
        j.close()
    return out


def bug(job):
    """One planted bug: does it break what had to stay, do the visible tests notice, and what does the gate say?"""
    t, base, (f, line, what, new), listed, inputs, a = job
    ids = () if a.unread else {k for _, k in listed}
    try:
        compile(new[f], f, "exec")
    except SyntaxError:
        return None
    j = Judge(t, new)
    try:
        breaks = slow = tried = 0
        for c, x in inputs:
            got = j.ask("new", c, .5)
            tried, slow, breaks = tried + 1, slow + (got["end"] == "slow"), breaks + bool(j.kinds.compare(c, x, got))
            if slow == 5:
                break
        differ = lambda c, x: j.kinds.compare(c, x, j.ask("new", c, .5))
        if not breaks:
            return {"task": t, "at": f"{f}:{line}", "what": what, "breaks": 0}
        silent = not any(differ(c, j.ask("old", c)) for c in seeds(t))
        right = put(base, f"{j.d}/base-program")
        j.w["base"] = Worker(right, j.d, "base", 0)
        real = lambda k: j.at(k, j.ask("base", k.case)) != j.at(k, j.ask("new", k.case, .5))
        found = {"scope": None, "blanket": None, "by": None}

        def stop(k):
            """The claims list the kinds of the program without the bug. Is this one not among them, and is the bug the reason?"""
            if k.fine or not real(k):
                return False
            if not found["scope"]:
                found.update(scope=round(k.seconds, 2), by=visible(k.diff.title()))
            if k.diff.id not in ids:
                found["blanket"] = round(k.seconds, 2)
            return found["blanket"] is not None
        gate(t, new, scoped(t, Unread() if a.unread else listed), a.seconds, 1, extra=a.extra, stop=stop, limit=.5)
    finally:
        j.close()
    return {"task": t, "at": f"{f}:{line}", "what": what, "breaks": breaks, "of": tried, "silent": silent, **found}


def planted(a):
    import grade
    known = json.load(open(f"{HERE}/results/correct{'-extra' if a.extra else ''}.json")) + json.load(open(f"{HERE}/results/controls{'-extra' if a.extra else ''}.json"))
    for t in a.tasks:
        base = load(f"{V2}/{BASES[t]}/program")
        listed = sorted({(k["claim"], k["id"]) for x in known if x["run"] == BASES[t] for k in x["kinds"] if k["claim"] is not None})
        inputs = stays(t, 60 if t == "desk" else 300)
        jobs = [(t, base, m, listed, inputs, a) for m in grade.planted(base, "python")]
        with cf.ProcessPoolExecutor(a.jobs) as ex:
            out = [x for x in ex.map(bug, jobs) if x]
        write(f"planted-{t}" + ("-extra" if a.extra else "") + ("-unread" if a.unread else ""), out)
        bad = [x for x in out if x["breaks"]]
        for name, some in (("all", bad), ("that the tests don't notice", [x for x in bad if x["silent"]])):
            print(f"{t}: {len(some)} bugs {name}: narrow claims catch {sum(x['scope'] is not None for x in some)}, one claim for everything {sum(x['blanket'] is not None for x in some)}", flush=True)
        for x in bad:
            if x["scope"] is None or x["blanket"] is None:
                print("   ", "missed by both" if x["scope"] is None else "only narrow", x["at"], x["what"], f"breaks {x['breaks']} of {x['of']}", "silent" if x["silent"] else "", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("what", choices=["known", "correct", "first", "controls", "blind", "new", "reached", "planted"])
    p.add_argument("--seeds", type=int, default=5)
    p.add_argument("--seconds", type=float, default=10)
    p.add_argument("--jobs", type=int, default=1)
    p.add_argument("--tasks", default=",".join(BASES), type=lambda s: s.split(","))
    p.add_argument("--extra", action="store_true")
    p.add_argument("--unread", action="store_true", help="planted: the conditions stay, but every kind inside of them is accepted")
    p.add_argument("--name", help="write to results/NAME.json")
    a = p.parse_args()
    a.tasks = a.tasks.split(",") if isinstance(a.tasks, str) else a.tasks
    if a.what == "known":
        many("known", KNOWN, a)
    elif a.what == "correct":
        many("correct", CORRECT, a)
    elif a.what == "first":
        many("first", CORRECT, a, claimed=False)
    elif a.what == "controls":
        many("controls", CONTROLS, a)
    elif a.what == "blind":
        many("blind", [r for r in CONTROLS if "intake" in r], a, files=False)
    elif a.what == "new":
        many("new", NEW, a)
    elif a.what == "reached":
        reached(a)
    else:
        planted(a)
