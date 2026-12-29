#!/usr/bin/env python3
"""Sends the patches of the pilots through `oopsie edit` instead of `oopsie patch`. No model.

usage: edits.py [--oopsie PATH] [--of pilot2] [--show TEXT]

Each patch meets the program that the agent had at that moment, without its claims. The base is the
program that the agent started with. Counts what is applied, and how long the reply is and takes.
What an agent would do with such a reply is not measured: only new runs can tell."""
import argparse, collections, concurrent.futures as cf, glob, json, os, statistics, subprocess, sys, tempfile, time

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
from replay import copy
from translate import today


def plain(text):
    out = []
    for l in text.split("\n"):
        w = l.split()
        if l.startswith("@"):
            if w[0] == "@delete" and len(w) > 1:
                out.append(f"delete {w[1]}")
        else:
            out.append(l)
    return "\n".join(out)


def patches(of):
    for d in sorted(glob.glob(f"{HERE}/{of}/*-R-*/")):
        start = None
        for l in open(d + "tools.jsonl"):
            t = json.loads(l)
            now = f"{d}version-{t['before']}"
            if not os.path.exists(now):
                continue
            start = start or now
            if t["patch"] and "--help" not in t["args"]:
                target = next((w.split("/")[-1] for w in t["args"].split() if w.endswith(".rat")), "main.rat")
                yield os.path.basename(d[:-1]), t["patch"], target, start, now, open(f"{d}patch-{t['patch']}").read(), open(f"{d}patch-{t['patch']}.out").read()


def one(a, p):
    run, name, target, start, now, text, reply = p
    try:
        old = json.loads(reply)
        old = "applied" if old.get("ok") else old.get("error", "refused")
    except ValueError:
        old = "text"
    with tempfile.TemporaryDirectory(prefix="ab-edits-") as d:
        copy(start, d)
        today(a.oopsie, d, "")
        subprocess.run([a.oopsie, "accept", "main.rat"], cwd=d, capture_output=True)
        copy(now, d)
        text = today(a.oopsie, d, plain(text))
        t = time.time()
        r = subprocess.run([a.oopsie, "edit", target if os.path.exists(f"{d}/{target}") else "main.rat"], cwd=d, input=text, capture_output=True, text=True)
        took = time.time() - t
    new = "crash" if r.returncode not in (0, 1, 2) else "usage" if '"usage"' in r.stdout else "not applied" if "NOT applied" in r.stdout else "applied, does not compile" if r.returncode == 2 else "applied"
    return dict(run=run, patch=name, old=old, new=new, was=len(reply), now=len(r.stdout), took=took, text=text, reply=r.stdout, err=r.stderr, before=reply)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--oopsie", default=f"{HERE}/../../../target/release/oopsie")
    p.add_argument("--of", default="pilot2")
    p.add_argument("--show")
    a = p.parse_args()
    a.oopsie = os.path.abspath(a.oopsie)
    with cf.ThreadPoolExecutor(4) as ex:
        rs = list(ex.map(lambda p: one(a, p), patches(a.of)))
    if a.show:
        for r in rs:
            if a.show in f"{r['run']}/{r['patch']}":
                print(f"##### {r['run']}/{r['patch']}: {r['old']} -> {r['new']}, {r['took']:.1f} s\n{r['text']}\n--- now\n{r['reply']}{r['err']}")
        return
    for (o, n), c in sorted(collections.Counter((r["old"], r["new"]) for r in rs).items(), key=lambda x: -x[1]):
        print(f"{c:4}  {o:14} -> {n}")
    for k, what in [("was", "bytes of the old replies"), ("now", "bytes of the new replies"), ("took", "seconds")]:
        v = sorted(r[k] for r in rs)
        print(f"{what}: median {statistics.median(v):.1f}, 90% below {v[len(v) * 9 // 10]:.1f}, most {v[-1]:.1f}, sum {sum(v):.0f}")


if __name__ == "__main__":
    main()
