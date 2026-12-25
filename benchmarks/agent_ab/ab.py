#!/usr/bin/env python3
"""Ratchet against Python: the same small model, tasks, budget and hidden tests.

usage: ab.py selftest                       are the hidden tests fair? reference programs must pass, the originals must fail
       ab.py run [--tasks calc,pack] [--reps 1] [--first 1] [--jobs 2] [--model ...] [--out results]
       ab.py report [--out results]         grade again from the saved programs, and print the tables
       ab.py replay [--bin target/release/ratchet]       submit the recorded patches again: what does the gate say now? no model

Needs the `claude` command, root or user namespaces (for jail.sh), pytest, mypy, and
`cargo build --release`.
"""
import argparse, concurrent.futures as cf, glob, hashlib, json, os, re, shlex, shutil, statistics, subprocess, sys, tempfile, time
from holdout import CASES, HERE, LOG
from translate import today

ROOT = os.path.dirname(os.path.dirname(HERE))
RATCHET = f"{ROOT}/target/release/ratchet"
TURNS, DOLLARS, SECONDS = 40, 0.25, 1200
SYSTEM = "You are a programming agent. Your only tool is a shell, which starts in your working directory."
LANGS = {
    "python": dict(file="main.py", start="start.py", language="Python 3.13, standard library only", run="python3 main.py",
                   tools="`pytest` and `mypy` are installed; keep your tests in `test_main.py`."),
    "ratchet": dict(file="main.rat", start="start.rat", language="Ratchet, which you haven't seen before", run="ratchet run --native main.rat",
                    tools="Begin with `ratchet spec`: it prints the whole language and how to check and change programs."),
}
# Added after the first runs: no agent used the claim gate unless it was told to.
LANGS["ratchet-patch"] = {**LANGS["ratchet"], "tools": LANGS["ratchet"]["tools"] + " Change functions that already exist only through `ratchet patch`, with the claim that fits the task; don't edit them in the file."}
TITLES = {"ratchet": "Ratchet", "python": "Python", "ratchet-patch": "Ratchet, told to use `patch`"}


def jail(lang, work, cmd, log="", stdin=b"", timeout=60):
    env = {**os.environ, "AB_LANG": lang.split("-")[0], "AB_WORK": work, "AB_LOG": log, "AB_RATCHET": RATCHET}
    env.pop("AB_INSIDE", None)
    env.pop("AB_TMP", None)
    p = subprocess.Popen([f"{HERE}/jail.sh", cmd], env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
    try:
        out, err = p.communicate(stdin, timeout)
        return p.returncode, out, err
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, 9)
        p.communicate()
        return None, b"", b"timeout"


def grade(task, lang, program, limit=20):
    """Run the hidden tests on a program. Returns {name: "" or what went wrong}."""
    res = {}
    with tempfile.TemporaryDirectory(prefix="ab-grade-") as d:
        def fresh():
            w = tempfile.mkdtemp(dir=d)
            open(f"{w}/{LANGS[lang]['file']}", "w").write(program)
            if task == "notes":
                os.mkdir(f"{w}/notes")
                open(f"{w}/log.txt", "w").write(LOG)
            return w
        run, base = LANGS[lang]["run"], None
        if lang != "python":
            base = fresh()
            code, out, err = jail(lang, base, "ratchet build main.rat -o main.exe")
            if code != 0:
                return {c[0]: "crash: does not compile" for c in CASES[task]()}
            run = "./main.exe"
        for name, given, want, files in CASES[task]():
            w = fresh()
            if base:
                shutil.copy(f"{base}/main.exe", w)
            trips = isinstance(given, list)     # pack each line, then unpack the result
            text = "\n".join(given) + "\n" if trips else given
            code, out, err = jail(lang, w, run, stdin=text.encode(), timeout=limit)
            if trips and code is not None:
                packed = out.decode("utf-8", "replace").split("\n")[:-1]
                code, out, err = jail(lang, w, run, stdin="".join(f"unpack {l}\n" for l in packed).encode(), timeout=limit)
                want = "".join(l + "\n" for l in want)
            why = ""
            if code is None:
                why = f"no answer in {limit} s"
            elif out != want.encode():
                a, b = out.decode("utf-8", "replace").split("\n"), want.split("\n")
                k = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
                why = ("crash: " if code else "") + f"line {k + 1}: {(a + ['nothing'])[k][:80]!r}, not {(b + ['nothing'])[k][:80]!r}" + (f"; {err.decode('utf-8', 'replace')[-200:]}" if code else "")
            elif files is not None:
                have = {f: open(f"{w}/notes/{f}", errors="replace").read() for f in os.listdir(f"{w}/notes")}
                extra = set(os.listdir(w)) - {"main.py", "main.rat", "main.exe", "notes", "log.txt", ".ratchet"}
                if have != files or extra or open(f"{w}/log.txt").read() != LOG:
                    why = f"files: {sorted(have)[:5]} {sorted(extra)}"
            res[name] = why
        if task == "notes" and "grep" not in program:
            res["uses grep"] = "it counts by itself"
    return res


def selftest():
    jobs = []
    for task in CASES:
        for lang in ("python", "ratchet"):
            l = LANGS[lang]
            for kind, name in [("reference", l["start"].replace("start", "ref")), ("original", l["start"])]:
                f = f"{HERE}/tasks/{task}/{name}"
                if os.path.exists(f) or kind == "reference":
                    jobs.append((task, lang, kind, open(f).read()))
    bad = 0
    with cf.ThreadPoolExecutor(3) as ex:
        for (task, lang, kind, _), r in zip(jobs, ex.map(lambda j: grade(j[0], j[1], j[3], 20 if j[2] == "reference" else 5), jobs)):
            fails = {k: v for k, v in r.items() if v}
            ok = bool(fails) == (kind == "original")
            bad += not ok
            print("ok " if ok else "BAD", task, lang, f"{kind}: fails {len(fails)} of {len(r)}", *(["" if ok else list(fails.items())[:3]]))
    return bad


# --- running an agent -----------------------------------------------------------------------

def lines(f):
    return [json.loads(l) for l in open(f)] if os.path.exists(f) else []


def typed(cmd):
    """The command as the agent wrote it, without what the shell tool wraps around it."""
    m = re.search(r"&& eval ('.*?)(?: < /dev/null)? && pwd -P >\| \S+$", cmd, re.S)
    try:
        return shlex.split(m[1])[0] if m else cmd
    except ValueError:
        return cmd


def agent(task, lang, rep, a):
    name, l = f"{task}-{lang}-{rep}", LANGS[lang]
    out = f"{a.out}/{name}"
    if os.path.exists(f"{out}/run.json"):
        return f"{name}: already there"
    with tempfile.TemporaryDirectory(prefix="ab-run-") as d:
        work, log = f"{d}/work", f"{d}/log"
        os.mkdir(work), os.mkdir(log), os.mkdir(f"{d}/tmp")
        begin = f"{HERE}/tasks/{task}/{l['start']}"
        before = ""
        if os.path.exists(begin):
            shutil.copy(begin, f"{work}/{l['file']}")
            before = open(begin).read()
        if task == "notes":
            os.mkdir(f"{work}/notes")
            open(f"{work}/log.txt", "w").write("first line\nsecond line\n")
        text = open(f"{HERE}/prompt.md").read().format(task=open(f"{HERE}/tasks/{task}/task.md").read().strip(), turns=TURNS, **{k: l[k] for k in ("language", "file", "run", "tools")})
        env = {**os.environ, "AB_LANG": lang.split("-")[0], "AB_WORK": work, "AB_LOG": log, "AB_TMP": f"{d}/tmp", "AB_RATCHET": RATCHET, "CLAUDE_CODE_SHELL_PREFIX": f"{HERE}/jail.sh"}
        env.pop("CLAUDE_EFFORT", None)
        cmd = ["claude", "-p", text, "--model", a.model, "--output-format", "stream-json", "--verbose", "--tools", "Bash", "--allowedTools", "Bash", "--system-prompt", SYSTEM, "--setting-sources", "",
               "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence", "--max-turns", str(TURNS), "--max-budget-usd", str(DOLLARS)]
        t = time.time()
        try:
            p = subprocess.run(cmd, cwd=work, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=SECONDS)
            raw = p.stdout
        except subprocess.TimeoutExpired as e:
            raw = (e.stdout or b"").decode()
        wall = time.time() - t
        # The command answers once more for each background job that ends later. Turns and tokens are
        # per answer and have to be added up; the cost is a running total.
        steps, ends = [], []
        for line in raw.split("\n"):
            m = json.loads(line) if line.startswith("{") else {}
            if m.get("type") in ("assistant", "user"):
                for b in m["message"]["content"] if isinstance(m["message"]["content"], list) else []:
                    if b["type"] == "text":
                        steps.append({"says": b["text"]})
                    elif b["type"] == "tool_use":
                        steps.append({"runs": b["input"].get("command", "")})
                    elif b["type"] == "tool_result":
                        c = b["content"] if isinstance(b["content"], str) else "".join(x.get("text", "") for x in b["content"])
                        steps.append({"gets": c if len(c) < 3000 else c[:2000] + f"\n... {len(c) - 3000} characters left out ...\n" + c[-1000:]})
            elif m.get("type") == "result":
                ends.append(m)
        os.makedirs(out, exist_ok=True)
        f = f"{work}/{l['file']}"
        program = open(f, errors="replace").read() if os.path.exists(f) else ""
        # The checks the agent leaves behind, run once more.
        if lang != "python":
            own = {"check": jail(lang, work, "ratchet check main.rat")[0]}
        else:
            own = {"pytest": jail(lang, work, "pytest -q", timeout=120)[0], "mypy": jail(lang, work, "mypy main.py", timeout=120)[0]}
        end = ends[-1] if ends else {}
        u = {k: sum(e["usage"].get(k, 0) for e in ends) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")}
        run = {"task": task, "lang": lang, "rep": rep, "model": a.model, "end": end.get("subtype", "timeout or crash"), "says": "\n".join((e.get("result") or "")[-400:] for e in ends), "turns": sum(e.get("num_turns", 0) for e in ends),
               "seconds": round(wall, 1), "tokens": {"in": u["input_tokens"] + u["cache_creation_input_tokens"] + u["cache_read_input_tokens"], "of which cached": u["cache_read_input_tokens"], "out": u["output_tokens"]},
               "dollars": round(end.get("total_cost_usd", 0), 4), "own checks": own, "started as": hashlib.md5(before.encode()).hexdigest()[:8] if before else "none"}
        hide = lambda s: s.replace(work, "/work").replace(d, "/run")
        open(f"{out}/{l['file']}", "w").write(program)
        if os.path.exists(f"{work}/test_main.py"):
            shutil.copy(f"{work}/test_main.py", out)
        with open(f"{out}/transcript.jsonl", "w") as o:
            o.write("".join(hide(json.dumps(s, ensure_ascii=False)) + "\n" for s in steps))
        with open(f"{out}/commands.jsonl", "w") as o:
            o.write("".join(json.dumps({**s, "cmd": hide(typed(s["cmd"]))}, ensure_ascii=False) + "\n" for s in lines(f"{log}/shell.jsonl")))
        with open(f"{out}/tools.jsonl", "w") as o:
            o.write("".join(hide(json.dumps(s)) + "\n" for s in lines(f"{log}/tools.jsonl")))
        for x in sorted(os.listdir(log)):
            if x.startswith(("patch-", "version-")):
                shutil.copy(f"{log}/{x}", f"{out}/{x}")
        json.dump(run, open(f"{out}/run.json", "w"), indent=1)
    return f"{name}: {run['end']}, {run['turns']} turns, {run['seconds']} s, {run['tokens']}, ${run['dollars']}"


# --- the report -----------------------------------------------------------------------------

known: dict[tuple[str, str, str], dict[str, str]] = {}


def graded(task, lang, program):
    key = (task, lang, program)
    if key not in known:
        known[key] = grade(task, lang, program)
    return known[key]


def refusals(run, tools, out):
    """The checks an agent ran on a program that passes every hidden test: how many, and how many
    of them failed. Checks are `ratchet check`, and `pytest` or `mypy`."""
    n = bad = 0
    for t in tools:
        a, f = t["args"].split(), f"{out}/version-{t['before']}"
        check = a[:1] == ["check"] if run["lang"] != "python" else t["tool"] in ("pytest", "mypy") or a[:2] in (["-m", "pytest"], ["-m", "mypy"])
        if check and t["before"] != run["started as"] and os.path.exists(f) and not any(graded(run["task"], run["lang"], open(f, errors="replace").read()).values()):
            n += 1
            bad += t["exit"] not in (0, 5)      # 5: pytest found no tests
    return n, bad


def flow_errors(out):
    """What the check on outside text (E130) said about each version, to be judged by hand."""
    res = set()
    for v in sorted(x for x in os.listdir(out) if x.startswith("version-")):
        with tempfile.TemporaryDirectory(prefix="ab-flow-") as d:
            shutil.copy(f"{out}/{v}", f"{d}/main.rat")
            p = subprocess.run([RATCHET, "check", "main.rat"], cwd=d, capture_output=True, text=True)
        res |= {f"{e['msg']}: {e['src']}" for e in json.loads(p.stdout or "{}").get("errors", []) if e.get("code") == "E130"}
    return sorted(res)

def first_try(run, tools, out):
    """Grade the first version of the program that the agent checked or ran. Returns (runs without
    a crash, passes every hidden test). Before its own tools could tell it anything, in other words."""
    seen = [h for t in tools for h in (t["before"], t["after"]) if h not in ("none", run["started as"])]
    f = f"{out}/version-{seen[0]}" if seen else f"{out}/{LANGS[run['lang']]['file']}"
    r = graded(run["task"], run["lang"], open(f, errors="replace").read())
    return not any(v.startswith("crash") for v in r.values()), not any(r.values())


def patch(work, text, *more):
    """Submit a patch to the program in `work`. Returns the gate's answer."""
    q = subprocess.run([RATCHET, "patch", "main.rat", *more], cwd=work, input=text, capture_output=True, text=True)
    return json.loads(q.stdout)


def right(task, before, text):
    """Is this edit right, whatever it claims? Apply it as `@change`, and run the hidden tests."""
    with tempfile.TemporaryDirectory(prefix="ab-patch-") as d:
        open(f"{d}/main.rat", "w").write(before)
        r = patch(d, re.sub(r"^@(claim )?(same|faster|extend|fix)\b", "@change", text, flags=re.M))
        return bool(r.get("applied")) and not any(graded(task, "ratchet", open(f"{d}/main.rat").read()).values())


def reasons(r):
    return [f"@{c['claim']} {c['name']}: {c.get('reason', '')}" for c in r.get("claims", []) if not c.get("holds")] or [r["error"] + ": " + json.dumps(r.get("failures", r.get("msg")))[:200]]


def only_untested(why):
    """The gate has no evidence against the claim, only none for it. Its other reasons come with a
    counterexample or a measurement, so there the claim was false."""
    return all(re.search("no input (reached|tested)|removes a guard", w) for w in why)


def rejected(out, task):
    """Edits the gate refused. Would they have been right? And was the claim true as well?"""
    res = []
    for f in sorted(x for x in os.listdir(out) if re.fullmatch(r"patch-\d+", x)):
        try:
            r = json.load(open(f"{out}/{f}.out"))
        except ValueError:
            continue
        if r.get("ok") or r.get("error") not in ("claim", "check", "denied"):
            continue
        good, why = right(task, open(f"{out}/{f}.before").read(), open(f"{out}/{f}").read()), reasons(r)
        res.append({"patch": f, "why": why, "edit was right": good, "claim was true": good and only_untested(why)})
    return res


def replay(a):
    """Submit every recorded patch again to the program it was written for."""
    todo = []
    for f in sorted(glob.glob(f"{a.out}/*/patch-*.out")):
        p, name = f[:-4], os.path.basename(os.path.dirname(f))
        then = json.load(open(f))
        # One patch named a file that isn't there, so there is nothing to submit it to.
        text, before = open(p).read(), None
        if os.path.exists(p + ".before"):
            with tempfile.TemporaryDirectory(prefix="ab-today-") as d:
                shutil.copy(p + ".before", f"{d}/main.rat")
                text = today(RATCHET, d, text)
                before = open(f"{d}/main.rat").read()
        todo.append((name, p, then, text, before))
    def one(x):
        name, p, then, text, before = x
        now = then
        if before is not None:
            with tempfile.TemporaryDirectory(prefix="ab-replay-") as d:
                open(f"{d}/main.rat", "w").write(before)
                now = patch(d, text)
        good = before is not None and right(name.split("-")[0], before, text)
        row = {"run": name, "patch": os.path.basename(p), "edit is right": good}
        for k, r in (("then", then), ("now", now)):
            why = [] if r.get("ok") else reasons(r)
            row[k] = {"accepted": bool(r.get("ok")), "why": why, "claim is true": good and only_untested(why)}
        row["now"]["notes"] = {k: c[k] for c in now.get("claims", []) for k in ("guards", "one_sided", "untested", "removed_guards") if k in c}
        return row
    with cf.ThreadPoolExecutor(3) as ex:
        rows = list(ex.map(one, todo))
    # A right edit was refused because of a guard, and the agent's next one that got through is the same
    # program without the guard. Submit the first, then take the guard out under `@same`.
    guards, last = [], {}
    for name, p, then, text, before in todo:
        if then.get("error") == "claim" and only_untested(reasons(then)):
            last[name] = (text, before)
        elif then.get("ok") and name in last:
            guarded, before = last.pop(name)
            for more in ([], ["--untested"]):
                with tempfile.TemporaryDirectory(prefix="ab-guard-") as d:
                    open(f"{d}/main.rat", "w").write(before)
                    assert patch(d, re.sub(r"^@(same|faster)\b", "@change", guarded, flags=re.M))["applied"]
                    r = patch(d, f"@same busiest {hashed(d, 'busiest')}\n{text[text.index('fn busiest('):]}", *more)
                (old, new), = [(x.strip(), y.strip()) for x, y in zip(guarded.splitlines(), text.splitlines()) if x != y and x[:1] == " " and "ex " not in x]
                guards.append({"edit": f"{name}: @same {' '.join(more + [''])}`{old}` -> `{new}`", "refused": not r.get("ok"), "why": [] if r.get("ok") else reasons(r)})
    # The bug this benchmark plants in `pack`, submitted as an edit that changes nothing.
    ref = open(f"{HERE}/tasks/pack/ref.rat").read()
    pack = re.search(r"^fn pack\(.*?^\}", ref, re.M | re.S)[0]
    bugs = []
    for limit in ("30", "28", "12"):
        with tempfile.TemporaryDirectory(prefix="ab-bug-") as d:
            open(f"{d}/main.rat", "w").write(ref)
            r = patch(d, f"@same pack {hashed(d, 'pack')}\n{pack.replace('run < 29', 'run < ' + limit)}\n")
            bugs.append({"edit": f"pack: @same `run < 29` -> `run < {limit}`", "refused": not r.get("ok"), "why": [] if r.get("ok") else reasons(r)})
    n = lambda k, f: sum(f(r, r[k]) for r in rows)
    right_refused, true_refused = lambda r, v: r["edit is right"] and not v["accepted"], lambda r, v: v["claim is true"] and not v["accepted"]
    wrong = lambda r, v: v["accepted"] and not r["edit is right"]
    print(f"{len(rows)} recorded patches, of which {sum(r['edit is right'] for r in rows)} pass every hidden test\n")
    print("| | recorded | this toolchain |\n|---|---|---|")
    for what, f in (("Accepted", lambda r, v: v["accepted"]), ("Right edits refused", right_refused), ("- and the claim was true as well", true_refused), ("Wrong edits accepted", wrong)):
        print(f"| {what} | {n('then', f)} | {n('now', f)} |")
    print(f"\nGuard deleted under `@same`, without and with `--untested`: {sum(g['refused'] for g in guards)} of {len(guards)} refused")
    print(f"Limit of `pack` changed under `@same`: {sum(b['refused'] for b in bugs)} of {len(bugs)} refused\n")
    for r in rows:
        if r["then"]["accepted"] != r["now"]["accepted"] or not r["now"]["accepted"]:
            say = lambda v: "accepted" if v["accepted"] else "refused"
            print(f"{r['run']} {r['patch']}: {say(r['then'])} -> {say(r['now'])}, the edit is {'right' if r['edit is right'] else 'wrong or never applied'}", *r["now"]["why"], *(f"{k}: {v}" for k, v in r["now"]["notes"].items()), sep="\n  ")
    for x in guards + bugs:
        print(f"{x['edit']}: {'refused' if x['refused'] else 'ACCEPTED'}", *x["why"], sep="\n  ")
    if not a.bin:
        json.dump({"patches": rows, "guards deleted": guards, "planted bug": bugs}, open(f"{a.out}/replay.json", "w"), indent=1, ensure_ascii=False)
    # Fails when a true claim is refused, or a deleted guard or a planted bug gets through.
    return n("now", true_refused) + n("now", wrong) + sum(not x["refused"] for x in guards + bugs)


def hashed(work, name):
    out = subprocess.run([RATCHET, "ls", "main.rat"], cwd=work, capture_output=True, text=True).stdout
    return next(l.split()[0] for l in out.splitlines() if f"fn {name}(" in l)


def report(a):
    rows = []
    def one(name):
        out = f"{a.out}/{name}"
        run, tools = json.load(open(f"{out}/run.json")), lines(f"{out}/tools.jsonl")
        r = graded(run["task"], run["lang"], open(f"{out}/{LANGS[run['lang']]['file']}").read())
        own = run["own checks"]
        done = run["end"] == "success" and "DONE" in run["says"]
        green = done and (own.get("check") == 0 if run["lang"] != "python" else own.get("pytest") in (0, 5))
        patches = [t for t in tools if t["patch"]]
        runs, right = first_try(run, tools, out)
        run.update({"first runs": runs, "first right": right, "holdout": {k: v for k, v in r.items() if v}, "cases": len(r), "done": done, "green": green, "checks of right programs": refusals(run, tools, out),
                    "flow errors": flow_errors(out) if run["lang"] != "python" else [], "patches": len(patches),
                    "rejected": rejected(out, run["task"]) if patches else []})
        run["passed"] = not run["holdout"]
        run["silent bug"] = done and not run["passed"]
        return run
    names = sorted(n for n in os.listdir(a.out) if os.path.exists(f"{a.out}/{n}/run.json"))
    with cf.ThreadPoolExecutor(3) as ex:
        rows = list(ex.map(one, names))
    json.dump(rows, open(f"{a.out}/graded.json", "w"), indent=1, ensure_ascii=False)
    def table(rows):
        by = {l: [r for r in rows if r["lang"] == l] for l in TITLES if any(r["lang"] == l for r in rows)}
        n = lambda rs, f: f"{sum(bool(f(r)) for r in rs)} of {len(rs)}"
        mid = lambda rs, f, s="{:,.0f}": s.format(statistics.median(map(f, rs))) + (f" ({s.format(min(map(f, rs)))} to {s.format(max(map(f, rs)))})" if len(rs) > 1 else "") if rs else "-"
        won = {l: [r for r in rs if r["passed"]] for l, rs in by.items()}
        told = {l: [r for r in rs if r["tokens"]] for l, rs in won.items()}
        untold = [f"`{r['task']}-{r['lang']}-{r['rep']}`" for rs in won.values() for r in rs if not r["tokens"]]
        refused = lambda rs, k: f"{sum(p[k] for r in rs for p in r['rejected'])} of {sum(r['patches'] for r in rs)}"
        out = [("First version compiles and never crashes", *(n(by[l], lambda r: r["first runs"]) for l in by)),
               ("First version passes all hidden tests", *(n(by[l], lambda r: r["first right"]) for l in by)),
               ("Final version passes all hidden tests", *(n(by[l], lambda r: r["passed"]) for l in by)),
               ("Silent bug: the agent says DONE, hidden tests fail", *(n(by[l], lambda r: r["silent bug"]) for l in by)),
               ("- and `check` or `pytest` passes on that program", *(n(by[l], lambda r: r["silent bug"] and r["green"]) for l in by)),
               ("False rejection: right edits refused by `patch`", *("no such gate" if l == "python" else refused(by[l], "edit was right") for l in by)),
               ("- and the claim was true as well", *("no such gate" if l == "python" else refused(by[l], "claim was true") for l in by)),
               ("False rejection: checks that failed on a right program", *("{1} of {0}".format(*map(sum, zip(*[r["checks of right programs"] for r in by[l]]))) if by[l] else "-" for l in by)),
               ("Turns, when solved: median (range)", *(mid(won[l], lambda r: r["turns"]) for l in by)),
               ("Tokens read and written, when solved", *(mid(told[l], lambda r: r["tokens"]["in"] + r["tokens"]["out"]) for l in by)),
               ("Tokens written, when solved", *(mid(told[l], lambda r: r["tokens"]["out"]) for l in by)),
               ("Seconds, when solved", *(mid(won[l], lambda r: r["seconds"]) for l in by)),
               ("Cost per run, all runs", *(f"${sum(r['dollars'] for r in by[l]) / max(1, len(by[l])):.3f}" for l in by))]
        return "\n".join(["| | " + " | ".join(TITLES[l] for l in by) + " |", "|---" * (len(by) + 1) + "|"] + ["| " + " | ".join(r) + " |" for r in out]
                         + ([f"\nNo token count was recorded for {' and '.join(untold)}. The two token rows leave it out; every other row counts it."] if untold else []))
    text = "## All tasks\n\n" + table([r for r in rows if r["lang"] in ("python", "ratchet")])
    for task in CASES:
        if some := [r for r in rows if r["task"] == task]:
            text += f"\n\n## {task}\n\n" + table(some)
    open(f"{a.out}/tables.md", "w").write(text + "\n")
    print(text)
    for r in rows:
        if r["holdout"] or r["rejected"] or r["flow errors"]:
            print(f"\n{r['task']}-{r['lang']}-{r['rep']}: fails {len(r['holdout'])} of {r['cases']}", *list(r["holdout"].items())[:3], *r["rejected"], *r["flow errors"], sep="\n  ")


p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
p.add_argument("do", choices=["selftest", "run", "report", "replay"])
p.add_argument("--tasks", default=",".join(CASES))
p.add_argument("--langs", default="python,ratchet")
p.add_argument("--reps", type=int, default=1)
p.add_argument("--first", type=int, default=1)
p.add_argument("--jobs", type=int, default=2)
p.add_argument("--model", default="claude-haiku-5-5")
p.add_argument("--out", default=f"{HERE}/results")
p.add_argument("--bin", help="another toolchain to replay with; then nothing is saved")
if __name__ == "__main__":
    a = p.parse_args()
    if a.do == "selftest":
        sys.exit(selftest() > 0)
    if a.do == "replay":
        RATCHET = os.path.abspath(a.bin) if a.bin else RATCHET
        sys.exit(replay(a) > 0)
    if a.do == "run":
        # The languages take turns, so that neither gets a busier hour.
        todo = [(t, l, k, a) for k in range(a.first, a.first + a.reps) for t in a.tasks.split(",") for l in a.langs.split(",")]
        with cf.ThreadPoolExecutor(a.jobs) as ex:
            for line in ex.map(lambda x: agent(*x), todo):
                print(line, flush=True)
    else:
        report(a)
