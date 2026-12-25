#!/usr/bin/env python3
"""Submits the patches of the pilot to today's gate, and says what it would do now. No model.

usage: replay.py [--ratchet PATH] [--forbid-change] [--show TEXT]

Each patch meets the program that the agent had at that moment. If that did not compile, the gate knows the last
version that did, as it would have if it had been there. `--forbid-change` submits them as an agent would
have to who may not claim `@change` without a limit. `--show`: the verdicts of all patches whose name contains TEXT."""
import argparse, collections, concurrent.futures as cf, glob, json, os, re, subprocess, sys, tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from translate import renamed, today


def copy(version, d):
    for f in glob.glob(f"{d}/**/*.rat", recursive=True):
        os.remove(f)
    for f in glob.glob(f"{version}/**/*.rat", recursive=True):
        to = os.path.join(d, os.path.relpath(f, version))
        os.makedirs(os.path.dirname(to), exist_ok=True)
        open(to, "w").write(open(f).read())


def patches(ratchet):
    for d in sorted(glob.glob(f"{HERE}/pilot/*-R-*/")):
        run = os.path.basename(d[:-1])
        good = None
        for l in open(d + "tools.jsonl"):
            t = json.loads(l)
            now = f"{d}version-{t['before']}"
            if good != now and os.path.exists(now + "/main.rat"):
                with tempfile.TemporaryDirectory(prefix="ab-replay-") as x:
                    copy(now, x)
                    today(ratchet, x, "")
                    if subprocess.run([ratchet, "check", "main.rat"], cwd=x, capture_output=True).returncode != 2:
                        good = now
            if t["patch"] and "--help" not in t["args"]:
                target = next((w.split("/")[-1] for w in t["args"].split() if w.endswith(".rat")), "main.rat")
                yield run, t["patch"], target, "--dry" in t["args"], (good, now), open(f"{d}patch-{t['patch']}").read(), open(f"{d}patch-{t['patch']}.out").read()


def submit(ratchet, versions, target, text, *options):
    good, now = versions
    with tempfile.TemporaryDirectory(prefix="ab-replay-") as d:
        if good and good != now:
            copy(good, d)
            today(ratchet, d, "")
            subprocess.run([ratchet, "check", "main.rat"], cwd=d, capture_output=True)
        copy(now, d)
        text = today(ratchet, d, text)
        known = subprocess.run([ratchet, "ls", target], cwd=d, capture_output=True, text=True).stdout
        out = subprocess.run([ratchet, "patch", target, *options], cwd=d, input=text, capture_output=True, text=True).stdout
        return json.loads(out), known


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ratchet", default=os.path.dirname(os.path.dirname(os.path.dirname(HERE))) + "/target/release/ratchet")
    ap.add_argument("--forbid-change", action="store_true")
    ap.add_argument("--show")
    a = ap.parse_args()
    a.ratchet = os.path.abspath(a.ratchet)
    n = collections.Counter()
    def one(x):
        run, name, target, dry, version, text, out = x
        return x, json.loads(out), *submit(a.ratchet, version, target, text, *(["--forbid-change"] if a.forbid_change else []))
    with cf.ThreadPoolExecutor(3) as ex:
        for (run, name, target, dry, version, text, _), then, now, known in ex.map(one, patches(a.ratchet)):
            if dry:
                continue
            if a.show and a.show in f"{run}/{name}":
                print(f"{run}/{name} {target}\n{renamed(text)}\n{json.dumps(now, indent=1, ensure_ascii=False)}\n")
            n["patches"] += 1
            n["accepted then"] += then["ok"]
            n["accepted now"] += now["ok"]
            if then["ok"] != now["ok"]:
                why = now.get("claims") or now.get("failures") or now.get("errors") or [now]
                why = [f"@{c['claim']} {c['name']}: {c['reason']}" for c in why if not c.get("holds", True)] or [str(w)[:300] for w in why[:2]]
                print(f"{run}/{name[-6:]} {'accepted' if now['ok'] else 'refused'} now:", *why, sep="\n    ")
            blind = now.get("not_compared", {})
            for c in now.get("claims", []):
                if c["claim"] != "change" or not re.search(rf"^\w+ fn {c['name']}\(", known, re.M):
                    continue
                n["`@change` of a function"] += 1
                if not a.forbid_change:
                    was = next((d for d in then.get("claims", []) if d["name"] == c["name"]), {})
                    n["  compared then"] += "cases" in was
                    n["  compared now"] += "cases" in c
                    n["  not compared now, and said so"] += c["name"] in blind
                    n["  not compared now, in silence"] += c["holds"] and "cases" not in c and c["name"] not in blind
                    if "note" in c:
                        n["  a stronger claim holds: " + re.search("@(same|extend)", c["note"])[0]] += 1
                else:
                    r = c.get("reason", "")
                    n["  accepted" if c["holds"] else "  refused, and told that this holds: " + re.search("`(@same|@extend)", r)[1] if "not needed" in r else "  refused, with an example" if "smallest_change" in c else "  refused: " + re.sub("`.*?`|[0-9a-f]{10}", "...", r)[:90]] += 1
    for k, v in n.items():
        print(f"{v:4} {k}")


if __name__ == "__main__":
    main()
