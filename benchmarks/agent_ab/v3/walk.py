#!/usr/bin/env python3
"""Puts the reference solutions in through `gate`, as an agent would, without a model: do the addresses work, does
`gate check` get to OK, and how much is there to read?

usage: walk.py [--tasks orders,rooms] [--texts FOLDER]      FOLDER: keeps what `gate` said
"""
import argparse, concurrent.futures as cf, difflib, os, shutil, sys, tempfile

sys.dont_write_bytecode = True
import gen
sys.path.insert(0, os.path.join(gen.HERE, "../../../pygate"))
from pygate.agent import Gate


def blocks(g, now):
    """The way from the program as it is to `now`, as text for `gate edit`."""
    out = []
    for f, text in now.items():
        new = text.rstrip("\n").split("\n")
        if f not in g.s["files"]:
            out += [f"@{f} new", *new]
            continue
        k = g.s["files"][f]
        for tag, a, b, c, d in difflib.SequenceMatcher(None, k["lines"], new, autojunk=False).get_opcodes():
            if tag == "insert":
                out += [f"@{f[:-3]} {k['ids'][a - 1] if a else 0}+", *new[c:d]]
            elif tag != "equal":
                out += [f"@{f[:-3]} {k['ids'][a]}-{k['ids'][b - 1]}", *new[c:d]]
    return "\n".join(out) + "\n"


def walk(task):
    with tempfile.TemporaryDirectory(prefix="ab-walk-") as d:
        shutil.copytree(gen.folders(task)[0], f"{d}/work")
        shutil.copytree(f"{gen.folders(task)[2]}/tests", f"{d}/work/tests")
        g, said = Gate(f"{d}/work", d), []
        want = gen.program(task, True)
        said.append(("show", g.do("show", [])[0]))
        said.append(("edit", g.do("edit", [], blocks(g, want))[0]))
        same = all(open(f"{d}/work/{f}").read() == s for f, s in want.items())
        # What an agent would write by hand is better than this: one want for each command that is different.
        for turn in range(4):
            bad = [k for k in g.s["kinds"] if not (k["claim"] and k["listed"])]
            if not bad:
                break
            for k in bad:
                verb = k["title"].split(":")[0]
                where = f"verb == '{verb}'" if verb not in ("line", "end", "program") else "verb == ''"
                have = next((w for w in g.s["wants"] if w["where"] == where), None)
                if not have:
                    g.s["wants"].append({"where": where, "why": "a test", "kinds": []})
                elif k["claim"]:
                    have["kinds"].append(k["id"])
            r = g.compare(6)
            said.append((f"want {turn + 1}", g.brief(r)))
        text, code = g.do("check", [])
        said.append(("check", text))
        return task, same, code, said, len(g.s["wants"])


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--tasks", default="desk,leases,orders," + ",".join(gen.MODELS)), p.add_argument("--texts")
    a = p.parse_args()
    bad = 0
    with cf.ProcessPoolExecutor(3) as ex:
        for task, same, code, said, wants in ex.map(walk, a.tasks.split(",")):
            bad += not same or code == 1
            print(f"{'ok ' if same and code != 1 else 'BAD'} {task}: {'the program is the reference' if same else 'ANOTHER PROGRAM'}; check ends with {code}, {wants} wants; characters to read: " + ", ".join(f"{n} {len(t):,}" for n, t in said), flush=True)
            for n, t in said if a.texts else ():
                os.makedirs(a.texts, exist_ok=True)
                open(f"{a.texts}/{task}-{n.replace(' ', '-')}.txt", "w").write(t + "\n")
    sys.exit(bad > 0)


if __name__ == "__main__":
    main()
