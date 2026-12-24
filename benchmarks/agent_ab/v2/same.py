#!/usr/bin/env python3
"""Rule 6: do the two starting programs of each task do the same? Random inputs, compared byte for byte.

usage: same.py [--n 10000] [--tasks holds,leases] [--ref]      --ref compares the two reference solutions
"""
import argparse, concurrent.futures as cf, glob, io, os, random, shutil, subprocess, sys, tempfile, types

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


def replicas(r):
    keys = ["a", "b", "é", "key"][:r.randrange(1, 5)]
    one = lambda: f"{r.randrange(r.choice([5, 200]))} {r.choice('xyz')} " + r.choice([f"set {r.choice(keys)} {r.choice(['1', '2', 'v w', ' '])}", f"set {r.choice(keys)} {r.randrange(9)}", f"del {r.choice(keys)}"])
    ask = lambda: r.choice([f"get {r.choice(keys)}", f"at {r.choice(keys)} {r.randrange(200)}", f"at {r.choice(keys)} {r.randrange(9)}", f"recent {r.randrange(5)}", "get", "recent x"])
    out = [one() for _ in range(r.choice([3, 20, 150, 400]))]
    if r.random() < .2:
        out.insert(r.randrange(len(out)), r.choice(["", "x a set k v", "5 a set k", "5 a del k v"]))
    return out + (["---"] if r.random() < .95 else []) + [ask() for _ in range(20)], {}


def units(r):
    amount = lambda: r.choice(["-", ""]) + r.choice([f"{r.randrange(30)}", f"{r.randrange(3)}.{r.randrange(100):02}", f"{r.randrange(1200)}.{r.randrange(10)}", "999999.99", "0.5", "1.", "0.125", "9999999999", f"{r.randrange(20)}.{r.randrange(1000):03}"])
    def one():
        n, v = r.choice(["a", "b", "né"]), r.choice(["add"] * 5 + ["interest", "interest", "charge", "shares", "shares", "show", "save", "export"])
        return {"add": f"add {n} {amount()}", "interest": f"interest {n} {r.choice([0, 1, 3, 5, 33, 50, 100, 101, 'x'])}", "charge": f"charge {n}", "shares": f"shares {n} {r.choice([1, 2, 3, 7, 100, 0])}"}.get(v, v)
    book = r.choice([None, None, "book 1\n", "book 1\na 5\nb -1250\n", "book 1\na 5", "book 1\na x\n", "book 2\na 5\n", "", "book 1\na 5\na 5\n", "book 1\nc 1234567890123\n"])
    return [one() for _ in range(r.randrange(1, 40))], {} if book is None else {"book.txt": book}


def journal(r):
    k, v = lambda: r.choice(["a", "b", "né", "a"]), lambda: r.choice(["1", "x y", "", " ", "commit 1", "é", "a\rb", "c\r"])
    def one():
        x = r.choice(["set"] * 4 + ["del", "del", "get", "get", "list", "begin", "end", "bad"])
        return {"set": f"set {k()} {v()}", "del": f"del {k()}", "get": f"get {k()}", "bad": r.choice(["", "set", "set a", "del a b", "fly", "commit 1"])}.get(x, x)
    whole = "set a 1\ncommit 1\nset b x y\nset né é\ndel a\ncommit 3\nset a é\rx\ncommit 1\n"
    file = r.choice([None, whole, whole.replace("3", "2"), whole + "set a 1\n", whole.replace("del a", "del c"), "\n", "", "commit 0\n"])
    return [one() for _ in range(r.randrange(1, 40))], {} if file is None else {"data.log": file}


def intake(r):
    field = lambda good, bad: r.choice(good if r.random() < .8 else bad)
    def one():
        f = [field(["ann", "bob-2", "a" * 20], ["Ann", "../ann", "", "2a", "a" * 21, "-a", "né", "a\r"]), field(["tea", "black  bread", " x ", "né", "a" * 30, "é" * 30], ["", "a" * 31, '"', 'x"y', "\r"]),
             field(["1", "007", "999"], ["0", "1000", "", "x", " 1", "1_0", "٣", "-1"]), field(["2024-02-29", "2000-02-29", "2023-12-31", "29.02.2024", "31.12.2000"], ["2023-02-29", "2100-02-29", "2024-2-9", "20240229", "2024-13-01", "2024-00-10", "2024-01-00", "1999-12-31", "2024-04-31", "9.2.2024", "31.04.2024", ""])]
        f = ['"' + x.replace('"', '""') + '"' if r.random() < .1 else x for x in f]
        return ",".join(f + ([""] if r.random() < .02 else []))
    return [one() for _ in range(r.randrange(1, 30))], {"orders/ann.txt": "2024-01-05 1 milk\n"}


GEN = {f.__name__: f for f in (holds, leases, replicas, units, journal, intake)}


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
    task, seed, py, rat = job
    lines, files = GEN[task](random.Random(seed))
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
            odd = [x for x in ex.map(compare, [(task, s, f"{d}/{task}/python", f"{d}/{task}/program") for s in range(a.n)], chunksize=50) if x]
            bad += bool(odd)
            print(f"{task}: {a.n} inputs, {len(odd)} differ", flush=True)
            for _, seed, lines, files, x, y in odd[:1]:
                print(" seed", seed, lines, files, "\n python ", x, "\n ratchet", y)
    sys.exit(bad)


if __name__ == "__main__":
    main()
