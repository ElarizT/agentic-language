#!/usr/bin/env python3
"""Random inputs for the nine new tasks, and rule 3 of the README: do the reference solution and the second
implementation in models.py say the same?

usage: gen.py [--n 3000] [--tasks returns,rooms]
"""
import argparse, concurrent.futures as cf, os, random, re, signal, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.append(os.path.join(os.path.dirname(HERE), "v2"))
import same
from models import MODELS


def returns(r):
    lines, files = same.stock(r)
    # Prices that are often close to what the pieces cost.
    return [re.sub(r"^(sell \S+ \S+) \d+ ", lambda m: f"{m[1]} {r.choice([0, 5, 10, 15, 20, 25, 30])} ", l) if r.random() < .7 else l for l in lines], files


def credit(r):
    lines, files = same.holds(r)
    n = lambda: r.choice(["1", "2", "5", "20", "99", "100", "101", "200", "250", "0", "x"]) if r.random() < .5 else str(r.randrange(1, 300))
    out = []
    for l in lines:
        out.append(re.sub(r"^((?:deposit|limit) \S+) (\d{1,2})$", lambda m: f"{m[1]} {m[2]}0", l))
        x = r.random()
        if x < .12:
            out.append(f"credit {r.choice(['a', 'b', 'c', 'né', 'long-name'])} {n()}")
        elif x < .22:
            out.append(f"capture {r.randrange(1, 9)} {n()}")
        elif x < .3:
            out.append(f"transfer {r.choice('abc')} {r.choice('abc')} {n()}")
        elif x < .4:
            out.append(r.choice(["show", "table"]))
        elif x < .45:
            out += ["batch", f"credit a {n()}", *([f"capture {r.randrange(1, 9)} {n()}"] * r.randrange(2)), f"transfer a {r.choice('abc')} {n()}", "end"]
        elif x < .46:
            out.append(r.choice(["credit a", "credit a 5 5", "capture 1 2 3", "capture 1 0"]))
    return out, files


def daybook(r):
    dates = ["2024-03-01", "2024-02-29", "2024-03-02", "2023-12-31", "2001-01-01"]
    items = ["tea", "black  bread", "né", "a" * 30, "x 1", "tea "]
    def one():
        if r.random() < .15:
            return same.intake(random.Random(r.random()))[0][0]
        d, q, i = r.choice(dates), r.choice(["1", "007", "999", "500", "12"]), r.choice(items)
        i = r.choice([i, f'"{i}"', f'" {i}"', '"a ""b"""', '"x,y"', "", '"z"q', 'q"z"'] if r.random() < .5 else [i])
        f = [r.choice(["ann", "ann", "bob-2"]), i, q, ".".join(d.split("-")[::-1]) if r.random() < .3 else d]
        return ",".join(" " * r.choice([0, 0, 0, 1, 2]) + x + " " * r.choice([0, 0, 0, 1, 3]) for x in f)
    have = [f"{r.choice(dates)} {r.randrange(1, 999)} {r.choice(items)}\n" for _ in range(r.randrange(6))]
    return [one() for _ in range(r.randrange(1, 25))], {"orders/ann.txt": "".join(have) or "2024-01-05 1 milk\n"}


def bills(r):
    lines, files = same.with_new("orders", r)
    out = []
    for l in lines:
        w = l.split(" ")
        if w[0] == "limit" and len(w) == 3 and r.random() < .7:
            l = f"limit {w[1]} {r.randrange(1, 3000) / 100:.2f}"
        out.append(f"{l} {r.choice(['nut', 'pin', 'nail'])}" if w[0] == "drop" and len(w) == 2 and r.random() < .6 else l)
        if r.random() < .08:
            out.append(r.choice(["open", "account ann", "account bo", "limit ann 5.00", "customers"]))
    return out, files


def rooms(r):
    out = [f"room {n} {r.choice([2, 4, 4, 8])} {r.choice([999, 800, 800, 1])}" for n in ("a", "b", "né")[:r.randrange(1, 4)]]
    who, room, made = lambda: r.choice(["ann", "bo", "é"]), lambda: r.choice(["a", "a", "b", "né"]), 0
    day = lambda: str(r.choice([1, 1, 1, 6, 7, 8, 13]))
    base = r.choice([9, 17])
    def time():
        a = base * 60 + r.choice([0, 15, 30, 45, 60, 65, 90, 120, 135, 420])
        b = min(1440, a + r.choice([15, 30, 45, 60, 61, 90, 180]) if r.random() < .97 else a)
        return " ".join(f"{t // 60:02}:{t % 60:02}" for t in (a, b))
    for _ in range(r.randrange(1, 45)):
        n = r.randrange(1, made + 2)
        v = r.choice(["book"] * 6 + ["find"] * 3 + ["move"] * 4 + ["cancel", "show", "show", "day", "day", "free", "free", "bill", "usage", "odd"])
        made += v in ("book", "find")
        out.append({"book": f"book {who()} {room()} {day()} {time()}", "find": f"find {who()} {r.choice([1, 2, 3, 4, 5, 9])} {day()} {time()}", "move": f"move {n} {day()} {time()}", "cancel": f"cancel {n}", "show": f"show {n}", "day": f"day {day()}",
                    "free": f"free {day()} {time()} {r.choice([1, 3, 5])}", "bill": f"bill {who()}", "usage": "usage",
                    "odd": r.choice(["", " ", "room a 1 1", "room x 0 5", "room x 5", "book ann a 1 9:00 10:00", "book ann a 1 10:00 24:01", "book ann a 1 10:60 11:00", "book ann zz 1 10:00 11:00", "book ann a 0 10:00 11:00", "book ann a 1 11:00 10:00", "free 1 10:00 11:00 x", "free 1 11:00 10:00 x", "day x", "usage 1", "bill", "move 1 1 10:00 10:00", "Day 1", "bill ann\r"])}[v])
    return out, {}


def league(r):
    teams = ["ann", "bo", "cy", "dé", "e-team"][:r.randrange(2, 6)]
    out = [f"team {t}" for t in teams]
    r.shuffle(out)
    t, few = lambda: r.choice(teams), r.random() < .6      # few goals: many teams with the same points
    for _ in range(r.randrange(1, 45)):
        n = lambda: str(r.choice([0, 0, 1, 1, 2, 3])) if few else str(r.choice([0, 1, 2, 5, 12]))
        v = r.choice(["result"] * 12 + ["remove", "minus", "minus", "table", "table", "table", "form", "team-info", "match", "best", "open", "leader", "leader", "odd"])
        out.append({"result": f"result {t()} {t()} {n()}:{n()}", "remove": f"remove {t()} {t()}", "minus": f"minus {t()} {r.choice([1, 1, 2, 3, 3, 6, 40])}", "form": f"form {t()}", "team-info": f"team-info {t()}", "match": f"match {t()} {t()}", "best": f"best {r.randrange(1, 5)}",
                    "odd": r.choice(["", " ", "team ann", "result ann bo 1", "result ann bo 1:x", "result ann bo 100:1", "result ann zz 1:1", "result ann bo 1:1:1", "minus ann", "minus ann 0", "minus ann x", "minus zz 1", "minus ann 100", "best 0", "best x", "form zz", "table 1", "match ann zz", "result ann ann 1:1", "Table", "leader\r"])}.get(v, v))
    return out, {}


def sheet(r):
    cell = lambda: r.choice("ABCD") + str(r.randrange(1, 5))
    def ref():
        c = cell()
        return r.choice(["", "", "", "$"]) + c[0] + r.choice(["", "", "", "$"]) + c[1]
    def formula(deep=0):
        x = r.random()
        if x < .3 or deep > 3:
            return r.choice(["1", "2", "3", "0", "0.5", "2.25", "10", "0.125", "7"])
        if x < .5:
            return ref()
        if x < .75:
            return formula(deep + 1) + r.choice(["+", "-", "*", "/", "^", "^", " + "]) + formula(deep + 1)
        if x < .85:
            return "-" + formula(deep + 1)
        if x < .9:
            return f"({formula(deep + 1)})"
        return f"{r.choice(['sum', 'min', 'max', 'avg', 'count'])}({','.join(r.choice([f'{ref()}:{ref()}', f'{ref()}:{ref()}', formula(deep + 2)]) for _ in range(r.choice([1, 1, 2])))})"
    out = []
    for _ in range(r.randrange(1, 40)):
        v = r.choice(["set"] * 9 + ["copy"] * 3 + ["clear", "get", "get", "text", "show", "show", "users", "odd"])
        value = r.choice([f"={formula()}"] * 6 + [str(r.randrange(-9, 30)), f"{r.randrange(-99, 99) / 8}", "text", "two words", "007", "-0", "1.", "é"])
        out.append({"set": f"set {cell()} {value}", "copy": f"copy {cell()} {cell()}", "clear": f"clear {cell()}", "get": f"get {cell()}", "text": f"text {cell()}", "show": "show", "users": f"users {cell()}",
                    "odd": r.choice(["", " ", "get", "get a1", "get A0", "get A100", "get AA1", "set A1", "set A1 ", "set A1 =", "set A1 =1+", "set A1 =(1", "set A1 =1)", "set A1 =foo(1)", "set A1 =sum()", "set A1 =A1:B2", "set A1 =+1", "set A1 =1,2", "set A1 =1.2.3", "set A1 =2**3", "set A1 =A1B2", "set A1 =A", "copy A1", "show 1", "Get A1", "set A1 =2(3)", "set A1 =sum(A1", "copy A1 Z99", "set A1 =$", "set A1 =$1"])}[v])
    return out, {}


def query(r):
    few = r.random() < .3
    n = lambda: r.choice(["", "", "5", "5", "7", "-2", "10", "05"] + ["x"] * few)
    names = ["ann", "bo", "é", "", "", "7", "Zed"]
    rows = lambda k, f: "".join(",".join(f(i)) + "\n" for i in range(r.randrange(k)))
    files = {"data/a.csv": "id,name,n\n" + rows(9, lambda i: (str(i), r.choice(names), n())), "data/b.csv": "name,city\n" + rows(6, lambda i: (r.choice(names), r.choice(["rome", "", "oslo"]))), "data/bad.csv": "x,y\n1\n"}
    out, tables, cols = ["t = load a", "u = load b"], ["t", "u"], {"t": ["id", "name", "n"], "u": ["name", "city"]}
    for k in range(r.randrange(1, 25)):
        t = r.choice(tables)
        c = r.choice(cols[t]) if r.random() < .95 else "zz"
        v = r.choice(["where"] * 4 + ["order"] * 4 + ["join"] * 2 + ["group"] * 2 + ["pick", "unique", "sum", "sum", "top", "top", "print", "save", "odd"])
        new = f"v{k}"
        made = {"where": f"where {t} {c} {r.choice(['=', '!=', '<', '>', '<=', '>='])} {r.choice(['5', '7', 'ann', 'bo', '-2', '05'])}", "order": f"order {t} {c}" + r.choice(["", " down"]), "group": f"group {t} {c} {r.choice(cols[t])}", "pick": f"pick {t} {c}", "unique": f"unique {t}", "join": f"join {t} {r.choice(['u', t])} name"}.get(v)
        if made:
            out += [f"{new} = {made}", f"print {new}"]
            ok = c in cols[t] or v == "unique"
            if ok and v in ("where", "order", "unique", "group", "pick"):
                tables.append(new)
                cols[new] = {"group": [c, "rows", "sum"], "pick": [c]}.get(v, cols[t])
        else:
            out.append({"sum": f"sum {t} {c}", "top": f"top {t} {c}", "print": f"print {t}", "save": f"save {t} {r.choice(['out', 'a'])}",
                        "odd": r.choice(["", "print", "print zz", "z = load zz", "z = load bad", "z = load ../a", "save t a/b", "z = where t id ~ 1", "z = where t id =", "z = order t id up", "z = pick t id id", "z = fly t", "sum t", "z = t", "z =", "print t "])}[v])
    return out, files


def wrap(r):
    word = lambda: r.choice(["a", "on", "the", "word", "longer", "sentence.", "é", "https://x.org/a,"] + ["x" * r.randrange(18, 70)] * (r.random() < .3))
    some = lambda k: " ".join(word() + " " * (r.random() < .05) for _ in range(r.randrange(1, k))).strip()
    out = []
    for _ in range(r.randrange(1, 25)):
        v = r.choice(["text", "text", "blank", "blank", "bullet", "number", "number", "number", "number", "quote", "quote", "gap", "title", "width", "plain", "odd"])
        deep = "  " * r.choice([0, 0, 0, 0, 1, 1, 2, 3, 6]) + " " * (r.random() < .05)
        out += {"text": [some(20)], "blank": [""], "bullet": [f"{deep}- {some(12)}"], "number": [f"{deep}{r.choice([1, 1, 2, 3, 8, 9, 98, 998])}. {some(12)}"], "quote": [f"> {some(12)}"], "gap": [">"] * r.choice([1, 1, 2]), "title": [f"# {some(6)}"], "width": [f".width {r.choice([20, 24, 30, 45])}"],
                "plain": ["```", f"  {some(30)}", "", "1. x", "```"], "odd": [r.choice([".width 5", ".width 100", "#x", "-x", "1.x", "1000. x", ">x", "  text", " ", "- ", "```"])]}[v]
    return out + ([r.choice([".contents", ".count", ".links"])] if r.random() < .15 else []), {}


GEN = {f.__name__: f for f in (returns, credit, daybook, bills, rooms, league, sheet, query, wrap)}
for t in ("desk", "leases", "orders"):
    GEN[t] = (lambda t: lambda r: same.with_new(t, r))(t)


def folders(task):
    """Where the starting program, the changed files of the reference solution, and the rest of a task are."""
    if task in MODELS:
        return f"{HERE}/tasks/{task}/start", f"{HERE}/tasks/{task}/ref", f"{HERE}/tasks/{task}"
    old = f"{os.path.dirname(HERE)}/v2/tasks/{task}"
    return f"{old}/python", f"{old}/ref/python", old


def program(task, ref):
    """The files of the starting program or of the reference solution, as text."""
    out = {}
    for d in folders(task)[:1 + ref]:
        for f in sorted(os.listdir(d)):
            if f.endswith(".py"):
                out[f] = open(f"{d}/{f}").read()
    return out


class Late(BaseException):
    pass


def late(*_):
    raise Late


def did(folder, lines, files, seconds=5):
    """What a program does, run inside this process: (exit code, what it printed, the files afterwards)."""
    signal.signal(signal.SIGALRM, late)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        end, out, left, _ = same.once(folder, "".join(l + "\n" for l in lines).encode(), files)
        return end, out.decode("utf-8", "replace"), {f: s.decode("utf-8", "replace") for f, s in left.items()}
    except Late:
        return "slow", "", {}
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)


def one(job):
    task, seed, folder = job
    lines, files = GEN[task](random.Random(seed))
    want = MODELS[task](lines, dict(files))
    if want is None:
        return "skipped"
    end, out, left = did(folder, lines, files)
    return None if (end, out, left) == (0, *want) else (seed, lines, files, want, (end, out, left))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--n", type=int, default=3000), p.add_argument("--tasks", default=",".join(MODELS))
    a = p.parse_args()
    bad = 0
    with tempfile.TemporaryDirectory() as d, cf.ProcessPoolExecutor(os.cpu_count()) as ex:
        for t in a.tasks.split(","):
            os.makedirs(f"{d}/{t}")
            for f, s in program(t, True).items():
                open(f"{d}/{t}/{f}", "w").write(s)
            got = list(ex.map(one, [(t, s, f"{d}/{t}") for s in range(a.n)], chunksize=20))
            odd = [x for x in got if x and x != "skipped"]
            bad += bool(odd)
            print(f"{t}: {a.n} inputs, {got.count('skipped')} left out, {len(odd)} differ", flush=True)
            for seed, lines, files, want, have in sorted(odd, key=lambda x: len(x[1]))[:1]:
                x, y = want[0].split("\n"), have[1].split("\n")
                k = next((k for k in range(max(len(x), len(y))) if x[k:k + 1] != y[k:k + 1]), -1)
                print(f" seed {seed}, end {have[0]}, row {k + 1}\n   model     {x[k:k + 2]}\n   reference {y[k:k + 2]}\n  ", " | ".join(lines), files if len(str(files)) < 900 else "", "\n   files", want[1] == have[2] or (want[1], have[2]))
    sys.exit(bad)


if __name__ == "__main__":
    main()
