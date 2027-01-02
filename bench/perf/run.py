#!/usr/bin/env python3
"""Reproducible performance suite for Oopsie runtime (-O3 & default -O2) vs C (-O3) and Python 3,
plus local toolchain latency measurements (build, check, show, edit).

Usage:
  bench/perf/run.py [--reps 5] [--skip-toolchain] [--json out.json] [workload...]
"""
import argparse
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
WORKLOADS = ["numloop", "textwrap", "table_agg", "ratmath"]


def find_oopsie():
    rel = os.path.join(ROOT, "target", "release", "oopsie")
    if os.path.isfile(rel):
        return rel
    quick = os.path.join(ROOT, "target", "quick", "oopsie")
    if os.path.isfile(quick):
        return quick
    dbg = os.path.join(ROOT, "target", "debug", "oopsie")
    if os.path.isfile(dbg):
        return dbg
    sys.exit("oopsie binary not found; run `cargo build --release` first")


def find_cc():
    cc = os.environ.get("CC")
    if cc and shutil.which(cc):
        return cc
    for cand in ("clang", "gcc", "cc"):
        if shutil.which(cand):
            return cand
    sys.exit("no C compiler found in PATH")


def time_cmd(cmd, reps, env=None, stdin_data=None):
    samples = []
    out = None
    for _ in range(reps):
        t0 = time.perf_counter()
        p = subprocess.run(
            cmd,
            input=stdin_data,
            capture_output=True,
            env=env,
            check=True,
        )
        dt_ms = (time.perf_counter() - t0) * 1000.0
        samples.append(dt_ms)
        out = p.stdout
    return {
        "best_ms": min(samples),
        "median_ms": statistics.median(samples),
        "samples_ms": samples,
        "stdout": out.decode("utf-8", errors="replace").strip(),
    }


def run_runtime_suite(oopsie, cc, workloads, reps):
    tmp = tempfile.mkdtemp(prefix="oopsie-perf-")
    results = {}
    ok = True
    try:
        cache_dir = os.path.join(tmp, "xdg_cache")
        os.makedirs(cache_dir, exist_ok=True)
        build_env = {**os.environ, "XDG_CACHE_HOME": cache_dir, "CC": cc}
        run_env = {**os.environ, "OOPSIE_THREADS": "1"}

        for w in workloads:
            oo_src = os.path.join(HERE, "oopsie", f"{w}.oopsie")
            c_src = os.path.join(HERE, "c", f"{w}.c")
            py_src = os.path.join(HERE, "py", f"{w}.py")

            # 1. Oopsie -O3 (emit-c + cc -O3)
            oo_c = os.path.join(tmp, f"{w}.oopsie.c")
            oo_o3 = os.path.join(tmp, f"{w}.oopsie.o3")
            subprocess.run([oopsie, "build", oo_src, "--emit-c", "-o", oo_c], check=True, env=build_env)
            subprocess.run(
                [cc, "-O3", "-std=gnu11", "-w", "-fno-math-errno", "-ffp-contract=off", "-falign-functions=64", "-o", oo_o3, oo_c, "-lm", "-lpthread"],
                check=True,
            )

            # 2. Oopsie default (-O2 via `oopsie build`)
            oo_o2 = os.path.join(tmp, f"{w}.oopsie.o2")
            subprocess.run([oopsie, "build", oo_src, "-o", oo_o2], check=True, stdout=subprocess.DEVNULL, env=build_env)

            # 3. C -O3
            c_o3 = os.path.join(tmp, f"{w}.c.o3")
            subprocess.run([cc, "-O3", "-std=gnu11", "-w", "-o", c_o3, c_src, "-lm"], check=True)

            r_o3 = time_cmd([oo_o3], reps, env=run_env)
            r_o2 = time_cmd([oo_o2], reps, env=run_env)
            r_c = time_cmd([c_o3], reps)
            r_py = time_cmd(["python3", py_src], max(1, min(reps, 3)))

            outputs = {
                "oopsie_o3": r_o3["stdout"],
                "oopsie_o2": r_o2["stdout"],
                "c_o3": r_c["stdout"],
                "python": r_py["stdout"],
            }
            if len(set(outputs.values())) != 1:
                ok = False
                print(f"MISMATCH in {w}: {outputs}", file=sys.stderr)

            results[w] = {
                "oopsie_o3_ms": r_o3["median_ms"],
                "oopsie_o2_ms": r_o2["median_ms"],
                "c_o3_ms": r_c["median_ms"],
                "python_ms": r_py["median_ms"],
                "vs_c_ratio": r_o3["median_ms"] / r_c["median_ms"] if r_c["median_ms"] > 0 else 0.0,
                "vs_py_speedup": r_py["median_ms"] / r_o3["median_ms"] if r_o3["median_ms"] > 0 else 0.0,
                "stdout": r_o3["stdout"],
            }
    finally:
        shutil.rmtree(tmp)
    return results, ok


def run_toolchain_suite(oopsie, cc):
    tmp = tempfile.mkdtemp(prefix="oopsie-tc-")
    tc = {}
    try:
        # Build latency on single-file workload (table_agg)
        single = os.path.join(HERE, "oopsie", "table_agg.oopsie")
        cache1 = os.path.join(tmp, "cache_single")
        env1 = {**os.environ, "XDG_CACHE_HOME": cache1, "CC": cc}
        exe1 = os.path.join(tmp, "table_agg.out")

        t0 = time.perf_counter()
        subprocess.run([oopsie, "build", single, "-o", exe1], check=True, stdout=subprocess.DEVNULL, env=env1)
        tc["build_single_cold_ms"] = (time.perf_counter() - t0) * 1000.0

        # Cold program rebuild with cached runtime object (rt-*.o kept)
        for f in os.listdir(os.path.join(cache1, "oopsie")):
            if not f.startswith("rt-"):
                os.remove(os.path.join(cache1, "oopsie", f))
        t0 = time.perf_counter()
        subprocess.run([oopsie, "build", single, "-o", exe1], check=True, stdout=subprocess.DEVNULL, env=env1)
        tc["build_single_rebuild_ms"] = (time.perf_counter() - t0) * 1000.0

        t0 = time.perf_counter()
        subprocess.run([oopsie, "build", single, "-o", exe1], check=True, stdout=subprocess.DEVNULL, env=env1)
        tc["build_single_warm_ms"] = (time.perf_counter() - t0) * 1000.0

        t0 = time.perf_counter()
        subprocess.run([oopsie, "build", single, "--emit-c", "-o", os.path.join(tmp, "emit.c")], check=True, env=env1)
        tc["emit_c_single_ms"] = (time.perf_counter() - t0) * 1000.0

        # Multi-file project latency (sheet starter if present)
        sheet_src = os.path.join(ROOT, "benchmarks", "agent_ab", "v3", "tasks", "sheet", "oopsie")
        if os.path.isdir(sheet_src):
            work = os.path.join(tmp, "sheet")
            shutil.copytree(sheet_src, work)
            main_f = os.path.join(work, "main.oopsie")
            cache2 = os.path.join(tmp, "cache_sheet")
            env2 = {**os.environ, "XDG_CACHE_HOME": cache2, "CC": cc}
            exe2 = os.path.join(tmp, "sheet.out")

            t0 = time.perf_counter()
            subprocess.run([oopsie, "build", main_f, "-o", exe2], check=True, stdout=subprocess.DEVNULL, env=env2)
            tc["build_sheet_cold_ms"] = (time.perf_counter() - t0) * 1000.0

            for f in os.listdir(os.path.join(cache2, "oopsie")):
                if not f.startswith("rt-"):
                    os.remove(os.path.join(cache2, "oopsie", f))
            t0 = time.perf_counter()
            subprocess.run([oopsie, "build", main_f, "-o", exe2], check=True, stdout=subprocess.DEVNULL, env=env2)
            tc["build_sheet_rebuild_ms"] = (time.perf_counter() - t0) * 1000.0

            t0 = time.perf_counter()
            subprocess.run([oopsie, "build", main_f, "-o", exe2], check=True, stdout=subprocess.DEVNULL, env=env2)
            tc["build_sheet_warm_ms"] = (time.perf_counter() - t0) * 1000.0

            t0 = time.perf_counter()
            subprocess.run([oopsie, "show", main_f], check=True, stdout=subprocess.DEVNULL, env=env2)
            tc["show_sheet_ms"] = (time.perf_counter() - t0) * 1000.0

            t0 = time.perf_counter()
            r = subprocess.run([oopsie, "check", main_f], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env2)
            assert r.returncode in (0, 1), f"check failed with {r.returncode}"
            tc["check_sheet_cold_ms"] = (time.perf_counter() - t0) * 1000.0

            t0 = time.perf_counter()
            r = subprocess.run([oopsie, "check", main_f], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env2)
            assert r.returncode in (0, 1), f"check failed with {r.returncode}"
            tc["check_sheet_warm_ms"] = (time.perf_counter() - t0) * 1000.0

            # Measure `oopsie edit` with a trivial 1-line edit in frac.oopsie
            frac_f = os.path.join(work, "frac.oopsie")
            edit_patch = b"big_is_zero.1: fn big_is_zero(a: Big) -> bool { return len(a.limbs) == 0 }\n"
            t0 = time.perf_counter()
            r = subprocess.run([oopsie, "edit", frac_f], input=edit_patch, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env2)
            assert r.returncode in (0, 1), f"edit noop failed with {r.returncode}"
            tc["edit_sheet_noop_ms"] = (time.perf_counter() - t0) * 1000.0

            # Second edit that actually changes a function body (triggers diff/compare)
            edit_patch2 = b"big_neg.2:   return Big { neg: a.neg && len(a.limbs) > 0, limbs: a.limbs }\n"
            t0 = time.perf_counter()
            r = subprocess.run([oopsie, "edit", frac_f], input=edit_patch2, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env2)
            assert r.returncode in (0, 1), f"edit semantic failed with {r.returncode}"
            tc["edit_sheet_semantic_ms"] = (time.perf_counter() - t0) * 1000.0
    finally:
        shutil.rmtree(tmp)
    return tc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=5)
    ap.add_argument("--skip-toolchain", action="store_true")
    ap.add_argument("--json", dest="json_out")
    ap.add_argument("workloads", nargs="*")
    args = ap.parse_args()

    oopsie = find_oopsie()
    cc = find_cc()
    workloads = args.workloads or WORKLOADS

    rt, ok = run_runtime_suite(oopsie, cc, workloads, args.reps)
    print(f"Compiler: {cc} | Reps: {args.reps} (median ms, single-threaded Oopsie)\n")
    print("| Workload | Oopsie -O3 (ms) | Oopsie -O2 (ms) | C -O3 (ms) | Python 3 (ms) | Oopsie/C | Py/Oopsie |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    for w, r in rt.items():
        print(
            f"| {w} | {r['oopsie_o3_ms']:.2f} | {r['oopsie_o2_ms']:.2f} | "
            f"{r['c_o3_ms']:.2f} | {r['python_ms']:.2f} | {r['vs_c_ratio']:.2f}x | {r['vs_py_speedup']:.1f}x |"
        )

    tc = {}
    if not args.skip_toolchain:
        tc = run_toolchain_suite(oopsie, cc)
        print("\nToolchain latency (ms):")
        print("| Operation | Time (ms) |")
        print("|---|---:|")
        for k, v in tc.items():
            print(f"| {k} | {v:.2f} |")

    if args.json_out:
        with open(args.json_out, "w") as f:
            json.dump({"cc": cc, "reps": args.reps, "runtime": rt, "toolchain": tc}, f, indent=2)

    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
