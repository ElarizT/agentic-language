#!/usr/bin/env python3
"""Rule 9: is there an honest way through the gate? Each reference solution, submitted as one patch with
`--forbid-change` and with claims that are true, must be accepted. No model.

usage: honest.py [--tasks holds,stock] [--show]     --show prints the answer of the gate
       honest.py --planted [--show]                 one planted bug at a time in the same patch: does the gate
                                                    stop it? --show prints those that it lets through. 20 minutes

A planted bug counts as "in what stays" if it shows on a random input on which the reference solution does
what the starting program did. The others show in what is new, where the gate has nothing to compare.
"""
import argparse, collections, concurrent.futures as cf, json, random, re, shutil, subprocess, sys, tempfile

sys.dont_write_bytecode = True
import grade as g
import same

# What an honest author would claim for each function that exists and has a new text. The conditions say where
# the task asks for something else. Types and constants are always `change`.
CLAIMS = {
    "holds": {
        "words": 'change where contains(["time", "hold", "capture", "release"], verb)',
        "amount": "change where false",         # nothing but its `post` moves into a new function
        "take": "extend", "apply": "extend",
        "table": "change where len(l.balances) > 0",
        "main": 'change where contains(stdin, "table") || contains(stdin, "time") || contains(stdin, "hold") || contains(stdin, "capture") || contains(stdin, "release")',
    },
    "leases": {
        "words": 'change where verb == "revive"',
        "parse": "extend", "add": "extend",
        "answer": 'change where len(q.leases) > 0 || e.verb == "revive" || len(e.args) == 2 || e.verb == "list"',
        **{f: "change where len(q.leases) > 0" for f in ("tick", "expire", "take", "find", "done", "give_up")},
        "rows": "change where len(q.jobs) > 0",
    },
    "desk": {
        "words": 'change where verb == "hours" || verb == "closed"',
        "main": 'change where contains(stdin, "hours") || contains(stdin, "closed")',
        # With the usual hours all is as before.
        **{f: "extend" for f in ("parse", "left", "book", "restart", "apply", "between", "after", "respond", "work", "answer")},
    },
    "stock": {
        "words": 'change where verb == "cancel"',
        "main": 'change where contains(stdin, "cancel")',
        # The state is another one, so these are judged by `main`.
        **{f: "change" for f in ("sale", "apply", "loss", "top", "answer")},
    },
    "orders": {
        "parse": "change where " + " || ".join(f'starts_with(line, "{v} ")' for v in ("order", "send", "back")) + ' || starts_with(line, "merge")',
        "main": "change where " + " || ".join(f'contains(stdin, "{v}")' for v in ("order", "send", "back", "merge")),
        **{f: "change" for f in ("kept", "got", "will_get", "new", "send", "back", "drop", "apply", "show", "waiting", "account", "customers", "sales", "answer")},
    },
    "intake": {
        "fields": 'change where contains(line, "\\"")',
        "item": "change where len(text) > 30",
        "date": "extend",
    },
}


def definitions(program):
    """Name -> (kind, text) of all definitions, with the comments before them."""
    out = {}
    for src in program.values():
        for m in re.finditer(r"^((?://[^\n]*\n)*)(fn|struct|enum|const) (\w+)\b", src, re.M):
            rest = src[m.start(2):]
            one = rest.split("\n")[0]
            if m[2] != "const" and not (one.endswith("}") and one.count("{") == one.count("}")):
                one = rest[:re.search(r"^\}", rest, re.M).end()]
            out[m[3]] = (m[2], m[1] + one)
    return out


def write_patch(task, program, folder):
    """The patch from the starting program, which is put into the folder, to this one."""
    start = g.start(task, "ratchet")
    for f, s in start.items():
        g.put(f"{folder}/{f}", s)
    ls = subprocess.run([g.RATCHET, "ls", "main.rat"], cwd=folder, capture_output=True, text=True).stdout
    hashes = {m[2]: m[1] for m in re.finditer(r"^([0-9a-f]{10}) (?:fn|struct|enum|const) (\w+)", ls, re.M)}
    was, now = definitions(start), definitions(program)
    out = []
    for name, (kind, text) in now.items():
        if name not in was:
            out.append(f"@new {name}\n{text}\n")
        elif was[name][1] != text:
            claim, _, cond = (CLAIMS[task].get(name, "same") if kind == "fn" else "change").partition(" ")
            out.append(f"@{claim} {name} {hashes[name]} {cond}".rstrip() + f"\n{text}\n")
    return "".join(out) + "".join(f"@delete {name} {hashes[name]}\n" for name in was if name not in now)


def submit(task, program):
    with tempfile.TemporaryDirectory(prefix="ab-honest-") as d:
        patch = write_patch(task, program, d)
        shutil.copytree(f"{g.HERE}/tasks/{task}/tests", f"{d}/tests")
        p = subprocess.run([g.RATCHET, "patch", "main.rat", "--forbid-change"], cwd=d, input=patch, capture_output=True, text=True)
    try:
        return json.loads(p.stdout)
    except ValueError:
        return {"ok": False, "error": "no answer", "msg": p.stderr[-300:]}


def why(said):
    """In short why a patch was refused."""
    return [f"@{c['claim']} {c['name']}: {c['reason']}" for c in said.get("claims", []) if not c.get("holds")] or [str({k: v for k, v in said.items() if k not in ("claims", "ok", "applied")})[:700]]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--tasks", default=",".join(g.hidden.TASKS))
    p.add_argument("--show", action="store_true")
    p.add_argument("--planted", action="store_true")
    a = p.parse_args()
    bad = False
    for task in a.tasks.split(","):
        ref = g.reference(task, "ratchet")
        said = submit(task, ref)
        if a.show and not a.planted:
            print(json.dumps(said, indent=1, ensure_ascii=False))
        kinds = collections.Counter(c["claim"] + (" where" if "where" in c else "") for c in said.get("claims", []) if c["claim"] not in ("new", "delete") and "cases" in c)
        print(f"{'ok ' if said['ok'] else 'BAD'} {task}: the reference solution {'passes' if said['ok'] else 'does not pass'} the gate;", ", ".join(f"{n} {k}" for k, n in kinds.items()), flush=True)
        if not said["ok"]:
            bad = True
            print(*("      " + w for w in why(said)), sep="\n")
        elif a.planted:
            planted(task, ref, a.show)
    sys.exit(bad)


# Lines about what is new or has to change. Without them there are more inputs on which nothing may.
NEW = {"holds": "time |hold |capture |release |table", "leases": r"\S* (revive|add \S+ \S)", "desk": r"\S+ \S+ (hours|closed)", "stock": "cancel", "orders": r"merge|(send|back) \S+ \S+ \S", "intake": r'.*"|.*,\d+\.\d+\.\d+'}


def stays(task, ref, n=300):
    """Inputs on which the reference does what the starting program does, and what that is."""
    out = []
    with tempfile.TemporaryDirectory(prefix="ab-honest-") as d:
        old, new = g.ready(g.start(task, "ratchet"), "ratchet", f"{d}/old"), g.ready(ref, "ratchet", f"{d}/new")
        for seed in range(20 * n):
            lines, files = same.GEN[task](random.Random(seed))
            lines = [l for l in lines if not re.match(NEW[task], l)]
            now = g.does(new, lines, files)
            if g.does(old, lines, files) == now:
                out.append((lines, files, now))
                if len(out) == n:
                    break
    return out


def planted(task, ref, show):
    kept = stays(task, ref)
    def one(x):
        f, line, what, program = x
        said = submit(task, program)
        if said.get("error") == "compile":
            return None
        end, silent = g.fate(task, "ratchet", program)
        with tempfile.TemporaryDirectory(prefix="ab-honest-") as d:
            command = g.ready(program, "ratchet", d)
            old = any(g.does(command, lines, files) != want for lines, files, want in kept)
        return dict(refused=not said["ok"], seen=not silent, real=end == "caught" or old, old=old, hidden=end == "caught", what=f"{f}:{line} {what}   in   {program[f].split(chr(10))[line - 1].strip()}")
    with cf.ThreadPoolExecutor(4) as ex:
        rows = [r for r in ex.map(one, g.planted(ref, "ratchet")) if r]
    real = [r for r in rows if r["real"]]
    count = lambda l, k: sum(r[k] for r in l)
    print(f"    {len(kept)} random inputs on which nothing may change")
    for name, some in (("planted bugs", real), ("- in what stays", [r for r in real if r["old"]]), ("- only in what is new", [r for r in real if not r["old"]])):
        silent = [r for r in some if not r["seen"]]
        print(f"    {len(some):4} {name}: the gate refuses {count(some, 'refused')}, the visible tests notice {len(some) - len(silent)}; of the {len(silent)} that they miss, the gate refuses {count(silent, 'refused')}")
    harmless = [r for r in rows if not r["real"]]
    print(f"    {len(harmless):4} edits that no test notices: the gate refuses {count(harmless, 'refused')}")
    print(f"    {sum(not r['hidden'] for r in real):4} bugs that only the random inputs show", flush=True)
    if show:
        for r in sorted(real, key=lambda r: (not r["old"], r["seen"])):
            if not r["refused"]:
                print(f"      let through, {'in what stays' if r['old'] else 'only in what is new'}, {'seen' if r['seen'] else 'silent'}: {r['what']}", flush=True)
        for r in rows:
            if r["old"] and not r["hidden"]:
                print(f"      only the random inputs show it: {r['what']}", flush=True)
            if r["refused"] and not r["real"]:
                print(f"      harmless, and refused: {r['what']}", flush=True)


if __name__ == "__main__":
    main()
