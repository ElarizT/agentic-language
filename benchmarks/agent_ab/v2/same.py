#!/usr/bin/env python3
"""Rule 6: do the two starting programs of each task do the same? Random inputs, compared byte for byte.

usage: same.py [--n 10000] [--tasks holds,leases] [--ref]      --ref compares the two reference solutions, and
                                                               gives them many of the new commands as well
"""
import argparse, concurrent.futures as cf, glob, io, os, random, re, shutil, subprocess, sys, tempfile, types

HERE = os.path.dirname(os.path.abspath(__file__))
RATCHET = os.path.dirname(os.path.dirname(os.path.dirname(HERE))) + "/target/release/ratchet"


def holds(r):
    n = lambda: r.choice(["1", "2", "5", "9", "20", "100", "0", "x", "999999999999", "1000000000000", "", "٣"]) if r.random() < .5 else str(r.randrange(1, 30))
    a = lambda: r.choice(["a", "b", "c", "né", "long-name"])
    def one():
        v = r.choice(["open", "open", "close", "deposit", "deposit", "deposit", "limit", "transfer", "transfer", "show", "batch", "end", "time", "hold", "hold", "capture", "release", "table"])
        return {"open": f"open {a()}", "close": f"close {a()}", "deposit": f"deposit {a()} {n()}", "limit": f"limit {a()} {n()}", "transfer": f"transfer {a()} {a()} {n()}", "time": f"time {r.randrange(60)}",
                "hold": f"hold {a()} {n()} {r.randrange(60)}", "capture": f"capture {r.randrange(9)}", "release": f"release {r.randrange(9)}"}.get(v, v)
    return [one() for _ in range(r.randrange(1, 60))], {}


def leases(r):
    t, out = 0, []
    for _ in range(r.randrange(1, 70)):
        t = max(0, t + r.choice([0, 0, 1, 3, 10, 29, 30, 31, -5]))
        v = r.choice(["add", "add", "take", "take", "take", "done", "fail", "beat", "list", "list", "revive"])
        j, w = r.choice(["a", "b", "c", "a-long-name-é-indeed"]), r.choice(["ann", "bob"])
        out.append({"add": f"{t} add {j}" + r.choice(["", "", " 2", " 1", " ٣", " 0"]), "take": f"{t} take {w}", "list": f"{t} list", "revive": f"{t} revive {j}"}.get(v, f"{t} {v} {w} {r.choice([str(r.randrange(12)), 'x'])}"))
        if r.random() < .02:
            out.append(r.choice(["", "x list", "5", "5 fly", " ", "1234567890 list"]))
    return out, {}


def desk(r):
    t, out, there = r.randrange(7) * 86400 + r.randrange(8, 17) * 3600, [], []
    who = lambda: r.choice(["ann", "bo", "é"])
    n = lambda: r.choice(["1", "60", "3600", "28800", "0", "", "x", "٣", "007", "12345678"]) if r.random() < .3 else str(r.randrange(1, 20000))
    for _ in range(r.randrange(1, 35)):
        t = max(0, t + r.choice([0, 0, 1, 59, 600, 1800, 3600, 7000, 16 * 3600] if r.random() < .97 else [-1]))
        at = f"{t // 86400} {t % 86400 // 3600:02}:{t % 3600 // 60:02}:{t % 60:02}"
        v = r.choice(["open"] * 5 + ["give"] * 3 + ["wait", "wait", "back", "back", "more", "left", "left", "done", "list", "list", "next", "work", "sum"])
        name = r.choice(there) if there and v != "open" and r.random() < .9 else r.choice(["a", "b", "c", "d", "né", "a-long-name"])
        words = {"open": [name, n()], "more": [name, n()], "give": [name, who()], "next": [who()], "work": [who()], "list": [], "sum": []}.get(v, [name])
        there = there + [name] if v == "open" else [x for x in there if x != name] if v == "done" else there
        out.append(" ".join([at, v, *words]))
        if r.random() < .05:
            out.append(r.choice(["", " ", "x", at, f"{at} ", f"{at} fly", f"{at}  list", f"{at} list ", f"{at} list x", f"{at} open a 5\r", f"{at} hours mon 08:00-12:00", f"{at} closed 9", "9 10:00 list", "9 24:00:00 list", "9 10:60:00 list",
                                 "9 10:00:60 list", "9 1:00:00 list", "123456 10:00:00 list", "x 10:00:00 list", "٣ 10:00:00 list", "9 10:00:00:00 list"]))
    return out, {}


def stock(r):
    n = lambda a, b: r.choice(["0", "", "x", "٣", "007", "999999", "1234567"]) if r.random() < .06 else str(r.randrange(a, b))
    out, made, sold, bought = [], 0, ["1"], ["nut"]
    for _ in range(r.randrange(1, 70)):
        who, entry = r.choice(["ann", "bo", "é"]), r.choice(sold[-5:]) if r.random() < .9 else str(r.randrange(15))
        v = "buy" if not out else r.choice(["buy"] * 4 + ["sell"] * 5 + ["back"] * 4 + ["lose", "min", "min", "stock", "stock", "sale", "sale", "profit", "buyer", "top", "short", "short", "value", "total", "odd"])
        item = r.choice(["nut", "nut", "pin", "né", "a-long-item"]) if v == "buy" or r.random() < .1 else r.choice(bought)
        bought += [item] * (v == "buy")
        out.append({"buy": f"buy {item} {n(1, 40)} {n(0, 30)}", "sell": f"sell {item} {n(1, 12)} {n(0, 30)} {who}", "back": f"back {entry} {n(1, 7)}", "lose": f"lose {item} {n(1, 7)}", "min": f"min {item} {n(0, 40)}", "stock": f"stock {item}", "profit": f"profit {item}",
                    "sale": f"sale {entry}", "buyer": f"buyer {who}", "top": f"top {n(1, 5)}", "odd": r.choice(["", " ", "buy", "fly 1", "stock  nut", "short x", "value ", "cancel 1", "stock nut\r", "Buy nut 1 1", "sell nut 1 1"])}.get(v, v))
        made += v in ("buy", "sell", "back", "lose")
        sold += [str(made)] * (v == "sell")
    return out, {}


def orders(r):
    n = lambda a, b: r.choice(["0", "", "x", "٣", "007", "999999", "1234567"]) if r.random() < .06 else str(r.randrange(a, b))
    m = lambda a, b: r.choice(["0.00", "", "1", "1.5", "0.005", "٣.00", "001.50", "999999.99", "1234567.00", "1.2.3", "-1.00", ".50"]) if r.random() < .06 else f"{r.randrange(a, b) / 100:.2f}"
    out, made = [f"item {i} {m(1, 400)}" for i in ("nut", "pin")], 0
    for _ in range(r.randrange(1, 70)):
        who, k = r.choice(["ann", "bo", "é", "a-long-name"]), n(1, made + 2)
        item = r.choice(["nut", "nut", "pin", "né", "a-long-item"])
        v = r.choice(["order"] * 6 + ["send"] * 8 + ["back"] * 4 + ["item", "offer", "offer", "rebate", "rebate", "limit", "pay", "pay", "drop", "drop", "show", "show", "show", "open", "open", "account", "account", "customers", "customers", "sales", "odd"])
        made += v == "order"
        out.append({"item": f"item {item} {m(1, 400)}", "offer": f"offer {item} {n(1, 15)} {m(1, 300)}", "rebate": f"rebate {who} {n(0, 103)}", "limit": f"limit {who} {m(500, 9000)}", "pay": f"pay {who} {m(1, 3000)}",
                    "order": f"order {who} {item} {n(1, 20)}", "send": f"send {k} {n(1, 9)}", "back": f"back {k} {n(1, 5)}", "drop": f"drop {k}", "show": f"show {k}", "account": f"account {who}", "sales": f"sales {item}",
                    "odd": r.choice(["", " ", "x", "open 1", "customers x", "order", "order ann nut", "order ann nut 1 pin 1", " open", "open ", "order  ann nut 1", "Order ann nut 1", "send 1", "send 1 nut 1", "merge ann bo", "drop", "sales", "pay ann 1.00\r"])}.get(v, v))
    return out, {}


def intake(r):
    field = lambda good, bad: r.choice(good if r.random() < .8 else bad)
    def one():
        f = [field(["ann", "bob-2", "a" * 20], ["Ann", "../ann", "", "2a", "a" * 21, "-a", "né", "a\r"]), field(["tea", "black  bread", " x ", "né", "a" * 30, "é" * 30], ["", "a" * 31, '"', 'x"y', "\r"]),
             field(["1", "007", "999"], ["0", "1000", "", "x", " 1", "1_0", "٣", "-1"]), field(["2024-02-29", "2000-02-29", "2023-12-31", "29.02.2024", "31.12.2000"], ["2023-02-29", "2100-02-29", "2024-2-9", "20240229", "2024-13-01", "2024-00-10", "2024-01-00", "1999-12-31", "2024-04-31", "9.2.2024", "31.04.2024", ""])]
        f = ['"' + x.replace('"', '""') + '"' if r.random() < .1 else x for x in f]
        return ",".join(f + ([""] if r.random() < .02 else []))
    return [one() for _ in range(r.randrange(1, 30))], {"orders/ann.txt": "2024-01-05 1 milk\n"}


GEN = {f.__name__: f for f in (holds, leases, desk, stock, orders, intake)}


def with_new(task, r):
    """Random input with many lines about what is new. For the other three tasks, GEN has enough of them."""
    lines, files = GEN[task](r)
    out, made = [], 0
    for l in lines:
        w = l.split(" ")
        out.append(l)
        if task == "desk" and re.match(r"\d+ \d\d:\d\d:\d\d ", l) and r.random() < .25:
            time = lambda: f"{r.randrange(24):02}:{r.choice(['00', '00', '30', '59'])}"
            shifts = [f"{time()}-{r.choice([time(), time(), time(), '24:00'])}" for _ in range(r.choice([0, 0, 1, 1, 1, 2, 3]))]
            new = [f"closed {max(0, int(w[0]) + r.randrange(-1, 12))}", *[" ".join(["hours", r.choice(["mon", "tue", "wed", "thu", "fri", "sat", "sun"]), *shifts])] * 3]
            odd = ["hours", "hours mo 08:00-09:00", "hours mon 24:00-08:00", "hours mon 8:00-09:00", "hours mon 08:00", "hours mon 08:60-09:00", "hours mon  08:00-09:00", "hours mon 08:00-25:00", "hours mon 08:00-24:01", "closed", "closed x", "closed 9 9"]
            out.append(f"{w[0]} {w[1]} {r.choice(new) if r.random() < .93 else r.choice(odd)}")
        elif task == "stock":
            made += w[0] in ("buy", "sell", "back", "lose")
            if r.random() < .3:
                out.append(f"cancel {r.randrange(1, made + 2)}" if r.random() < .93 else r.choice(["cancel", "cancel 0", "cancel x", "cancel 1 1", "cancel 007", "cancel ٣"]))
        elif task == "orders":
            item = lambda: r.choice(["nut", "nut", "pin", "né", "a-long-item"])
            if w[0] == "order" and len(w) == 4 and r.random() < .6:
                out[-1] += "".join(f" {item()} {r.randrange(1, 20) if r.random() < .95 else r.choice(['0', 'x', ''])}" for _ in range(r.choice([1, 1, 2, 3])))
            elif w[0] in ("send", "back") and len(w) == 3 and r.random() < .7:
                out[-1] = f"{w[0]} {w[1]} {item()} {w[2]}"
            if r.random() < .05:
                out.append(f"merge {r.choice(['ann', 'bo', 'é', 'a-long-name'])} {r.choice(['ann', 'bo', 'é', 'a-long-name', 'cy'])}")
    return out, files


code = {}


def python(folder, stdin):
    """Run main.py inside this process, with fresh modules: starting Python 60,000 times takes too long."""
    if folder not in code:
        code[folder] = {os.path.basename(f)[:-3]: compile(open(f).read(), f, "exec") for f in glob.glob(folder + "/*.py")}

    class Finder:
        def find_spec(self, name, path=None, target=None):
            return __import__("importlib.machinery").machinery.ModuleSpec(name, self) if name in code[folder] else None

        def create_module(self, spec):
            return None

        def exec_module(self, m):
            exec(code[folder][m.__name__], m.__dict__)

    for name in code[folder]:
        sys.modules.pop(name, None)
    keep, out = (sys.stdin, sys.stdout), io.TextIOWrapper(io.BytesIO(), encoding="utf-8", newline="\n")
    sys.stdin, sys.stdout = io.TextIOWrapper(io.BytesIO(stdin), encoding="utf-8"), out
    finder = Finder()
    sys.meta_path.insert(0, finder)
    m = types.ModuleType("__main__")
    try:
        exec(code[folder]["main"], m.__dict__)
        end, err = 0, ""
    except Exception as e:
        end, err = 1, repr(e)
    finally:
        sys.meta_path.remove(finder)
        sys.stdin, sys.stdout = keep
    out.flush()
    return end, out.buffer.getvalue(), err


def once(run, stdin, files):
    here = os.getcwd()
    with tempfile.TemporaryDirectory() as w:
        for f, s in files.items():
            os.makedirs(os.path.dirname(f"{w}/{f}"), exist_ok=True)
            open(f"{w}/{f}", "w", newline="").write(s)
        os.chdir(w)
        try:
            if os.path.isdir(run):
                end, out, err = python(run, stdin)
            else:
                p = subprocess.run([run], input=stdin, capture_output=True, timeout=60)
                end, out, err = p.returncode, p.stdout, p.stderr[-300:]
        finally:
            os.chdir(here)
        left = {os.path.relpath(f"{a}/{x}", w): open(f"{a}/{x}", "rb").read() for a, _, fs in os.walk(w) for x in fs}
        return end, out, left, err


def compare(job):
    task, seed, py, rat, ref = job
    lines, files = (with_new if ref else lambda t, r: GEN[t](r))(task, random.Random(seed))
    stdin = "".join(l + "\n" for l in lines).encode()
    a, b = once(py, stdin, files), once(rat, stdin, files)
    return None if a[:3] == b[:3] else (task, seed, lines, files, a, b)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--n", type=int, default=10000), p.add_argument("--tasks", default=",".join(GEN)), p.add_argument("--ref", action="store_true")
    a = p.parse_args()
    bad = 0
    with tempfile.TemporaryDirectory() as d, cf.ProcessPoolExecutor(os.cpu_count()) as ex:
        for task in a.tasks.split(","):
            for lang, ext in (("python", "py"), ("ratchet", "rat")):
                shutil.copytree(f"{HERE}/tasks/{task}/{lang}", f"{d}/{task}/{lang}")
                if a.ref:
                    shutil.copytree(f"{HERE}/tasks/{task}/ref/{lang}", f"{d}/{task}/{lang}", dirs_exist_ok=True)
            subprocess.run([RATCHET, "build", f"{d}/{task}/ratchet/main.rat", "-o", f"{d}/{task}/program"], check=True, stdout=subprocess.DEVNULL)
            odd = [x for x in ex.map(compare, [(task, s, f"{d}/{task}/python", f"{d}/{task}/program", a.ref) for s in range(a.n)], chunksize=50) if x]
            bad += bool(odd)
            print(f"{task}: {a.n} inputs, {len(odd)} differ", flush=True)
            for _, seed, lines, files, x, y in odd[:1]:
                print(" seed", seed, lines, files, "\n python ", x, "\n ratchet", y)
    sys.exit(bad)


if __name__ == "__main__":
    main()
