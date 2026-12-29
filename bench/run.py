#!/usr/bin/env python3
"""Compile each kernel in every language, check that outputs agree, and time them.

usage: bench/run.py [--reps N] [--no-python] [kernel...]
Times are the best of N runs of the whole process, run one at a time.
"""
import argparse, json, os, shutil, subprocess, sys, tempfile, time

here = os.path.dirname(os.path.abspath(__file__))
root = os.path.dirname(here)
kernels = ["fib", "sieve", "nbody", "matmul", "trees", "maps", "words"]
langs = {
    "oopsie": ("oopsie", [os.path.join(root, "target/release/oopsie"), "build", "{src}", "-o", "{exe}"]),
    "oopsie, 1 thread": ("oopsie", [os.path.join(root, "target/release/oopsie"), "build", "{src}", "-o", "{exe}"]),
    "c": ("c", ["clang", "-O2", "-w", "{src}", "-o", "{exe}", "-lm"]),
    "rust": ("rs", ["rustc", "-O", "-C", "codegen-units=1", "-A", "warnings", "{src}", "-o", "{exe}"]),
    "go": ("go", ["go", "build", "-o", "{exe}", "{src}"]),
    "node": ("js", None),
    "python": ("py", None),
}
dirs = {"oopsie": "oopsie", "c": "c", "rs": "rust", "go": "go", "js": "js", "py": "py"}
a = argparse.ArgumentParser()
a.add_argument("--reps", type=int, default=3)
a.add_argument("--no-python", action="store_true")
a.add_argument("--json")
a.add_argument("kernels", nargs="*")
a = a.parse_args()
kernels = a.kernels or kernels
if a.no_python:
    del langs["python"]
tmp = tempfile.mkdtemp(prefix="oopsie-bench-")
rows, bad = {}, False
try:
    for k in kernels:
        want = None
        rows[k] = {}
        for lang, (ext, cc) in langs.items():
            src = os.path.join(here, dirs[ext], f"{k}.{ext}")
            if not os.path.exists(src):
                continue
            # CPython would need many minutes for the full n-body run.
            scale, args = 1, []
            if lang == "python" and k == "nbody":
                scale, args = 100, ["100000"]
            if cc:
                exe = os.path.join(tmp, f"{k}-{lang}".replace(" ", "_"))
                subprocess.run([x.format(src=src, exe=exe) for x in cc], check=True, stdout=subprocess.DEVNULL, env={**os.environ, "GO111MODULE": "off"})
                cmd = [exe]
            else:
                cmd = [{"node": "node", "python": "python3"}[lang], src, *args]
            best = None
            for _ in range(1 if lang == "python" else a.reps):
                t = time.perf_counter()
                env = {**os.environ, "OOPSIE_THREADS": "1"} if "1 thread" in lang else None
                out = subprocess.run(cmd, check=True, capture_output=True, env=env).stdout
                t = (time.perf_counter() - t) * scale
                best = t if best is None else min(best, t)
            if scale == 1:
                want = want or out
                if out != want:
                    bad = True
                    print(f"{k}: {lang} printed something else:\n{out.decode()}\nexpected:\n{want.decode()}", file=sys.stderr)
            rows[k][lang] = best
finally:
    shutil.rmtree(tmp)
print("| kernel | " + " | ".join(langs) + " |")
print("|---" * (len(langs) + 1) + "|")
for k, r in rows.items():
    print(f"| {k} | " + " | ".join(f"{r[l]:.2f}" if l in r else "-" for l in langs) + " |")
if a.json:
    json.dump(rows, open(a.json, "w"), indent=1)
sys.exit(bad)
