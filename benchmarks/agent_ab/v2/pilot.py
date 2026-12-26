#!/usr/bin/env python3
"""The second benchmark: runs agents on the six tasks, and reports.

usage: pilot.py plan                       the runs in their order, and the prompts; starts nothing
       pilot.py run [--reps 2] [--jobs 3] [--total 2.5]      never starts a run twice, stops at the total cost
       pilot.py read --name RUN            prints a transcript to read, long steps shortened
       pilot.py report                     grades the saved programs, writes graded.json, gate.json, table.md
"""
import argparse, collections, concurrent.futures as cf, functools, glob, json, os, random, re, shlex, shutil, signal, statistics, subprocess, sys, tempfile, threading, time

sys.dont_write_bytecode = True
import grade as g, honest

HERE, RATCHET = g.HERE, g.RATCHET
TURNS, DOLLARS, SECONDS = 60, 0.25, 2700
SYSTEM = "You are a programming agent. Your only tool is a shell, which starts in your working directory."
PYTHON = dict(lang="python", language="Python 3.13, standard library only", run="python3 main.py", tools="`pytest` and `mypy` are installed.")
ARMS = {
    "P": PYTHON,
    "P+": {**PYTHON, "tools": PYTHON["tools"] + " So is `hypothesis`. When you change a function that exists, keep the old version and compare the two on many random inputs before you finish: they may differ only where the task asks for it."},
    "R": dict(lang="ratchet", language="Ratchet, which you haven't seen before", run="ratchet run --native main.rat", flags="--forbid-change",
              tools="Begin with `ratchet spec`: it prints the whole language and how to check and change programs. Change functions that already exist only through `ratchet patch`, with the claim that fits the task; don't edit them in the file. It runs with `--forbid-change`: the old and the new version may differ only where the task asks for it, and you say with `where` where that is."),
}
TITLES = {"P": "Python", "P+": "Python that compares", "R": "Ratchet through `patch`"}
# What must not reach an agent from the session that runs the benchmark. The commands of an agent
# get an empty environment from jail.sh anyway; this is about what the `claude` command tells it.
DROP = ("CLAUDE_EFFORT", "CLAUDE_CODE_USER_EMAIL", "CLAUDE_ADDITIONAL_DIRECTORIES", "CLAUDE_CODE_CHILD_NOTES_DIR", "CLAUDE_CODE_MESSAGING_SOCKET", "CLAUDE_CODE_MESSAGING_TOKEN", "DOCUMENTS_MCP_SCRATCH_ROOT",
        "GH_TOKEN", "GITHUB_TOKEN", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "CLOUDSDK_AUTH_ACCESS_TOKEN", "AB_INSIDE")


def prompt(task, arm):
    return open(f"{HERE}/prompt.md").read().format(task=open(f"{HERE}/tasks/{task}/task.md").read().strip(), turns=TURNS, **{k: ARMS[arm][k] for k in ("language", "run", "tools")})


def plan(a):
    """In each repetition every task and arm once, in random order: no arm runs at a better time."""
    out = []
    for rep in range(1, a.reps + 1):
        block = [(t, arm, rep) for t in g.hidden.TASKS for arm in ARMS]
        random.Random(rep).shuffle(block)
        out += block
    return out


def lines(f):
    return [json.loads(l) for l in open(f)] if os.path.exists(f) else []


def typed(cmd):
    """The command as the agent wrote it, without what the shell tool wraps around it."""
    m = re.search(r"&& eval ('.*?)(?: < /dev/null)? && pwd -P >\| \S+$", cmd, re.S)
    try:
        return shlex.split(m[1])[0] if m else cmd
    except ValueError:
        return cmd


def folder(task, arm, work):
    """What the agent finds in its folder."""
    for f, s in g.start(task, ARMS[arm]["lang"]).items():
        g.put(f"{work}/{f}", s)
    shutil.copytree(f"{HERE}/tasks/{task}/tests", f"{work}/tests")
    shutil.copy(f"{HERE}/run.sh", f"{work}/tests/run.sh")


def agent(task, arm, rep, a):
    name, x = f"{task}-{arm}-{rep}", ARMS[arm]
    out = f"{a.out}/{name}"
    with tempfile.TemporaryDirectory(prefix="ab-run-") as d:
        work, log = f"{d}/work", f"{d}/log"
        for f in (work, log, f"{d}/tmp"):
            os.mkdir(f)
        folder(task, arm, work)
        env = {k: v for k, v in os.environ.items() if k not in DROP}
        env.update(TMPDIR="/tmp", TMP="/tmp", TEMP="/tmp", AB_LANG=x["lang"], AB_WORK=work, AB_LOG=log, AB_TMP=f"{d}/tmp", AB_RATCHET=RATCHET, AB_FOLDER="1", AB_PATCH_FLAGS=x.get("flags", ""), **x.get("env", {}),
                   # The output of a command in the background is written where the jail can't see it.
                   CLAUDE_CODE_DISABLE_BACKGROUND_TASKS="1", CLAUDE_CODE_SHELL_PREFIX=f"{os.path.dirname(HERE)}/jail.sh")
        cmd = [a.claude, "-p", prompt(task, arm), "--model", a.model, "--output-format", "stream-json", "--verbose", "--tools", "Bash", "--allowedTools", "Bash", "--system-prompt", SYSTEM, "--setting-sources", "",
               "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence", "--max-turns", str(TURNS), "--max-budget-usd", str(DOLLARS)]
        t = time.time()
        p = subprocess.Popen(cmd, cwd=work, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
        late = False
        try:
            raw, err = p.communicate(timeout=SECONDS)
        except subprocess.TimeoutExpired:
            late = True
            os.killpg(p.pid, signal.SIGKILL)
            raw, err = p.communicate()
        wall = time.time() - t
        steps, ends, tools = [], [], None
        for line in raw.split("\n"):
            try:
                m = json.loads(line) if line.startswith("{") else {}
            except ValueError:      # cut off when the run was killed
                m = {}
            if m.get("type") == "system" and m.get("subtype") == "init":
                tools = {"tools": m.get("tools"), "mcp": [s.get("name") for s in m.get("mcp_servers", [])]}
            elif m.get("type") in ("assistant", "user"):
                c = m["message"]["content"]
                for b in c if isinstance(c, list) else [{"type": "text", "text": c}]:
                    if b["type"] == "text":
                        steps.append({"says" if m["type"] == "assistant" else "told": b["text"]})
                    elif b["type"] == "tool_use":
                        steps.append({"runs": b["input"].get("command", "")})
                    elif b["type"] == "tool_result":
                        c = b["content"] if isinstance(b["content"], str) else "".join(x.get("text", "") for x in b["content"])
                        steps.append({"gets": c if len(c) < 3000 else c[:2000] + f"\n... {len(c) - 3000} characters left out ...\n" + c[-1000:]})
            elif m.get("type") == "result":
                ends.append(m)
        end = ends[-1] if ends else {}
        # Each answer brings its own count and all of them have to be added up; the cost is a running
        # total. A count that isn't there stays missing: nothing is estimated in its place.
        counted = ends and all(e.get("usage") for e in ends)
        u = {k: sum(e["usage"].get(k, 0) for e in ends) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")} if counted else None
        began, ended = lines(f"{log}/started.jsonl"), lines(f"{log}/shell.jsonl")
        came_back = {s["start"] for s in ended}
        run = {"task": task, "arm": arm, "rep": rep, "model": a.model, "end": "out of time" if late else end.get("subtype", "no result"), "says": "\n".join(e.get("result") or "" for e in ends), "answers": len(ends),
               "turns": sum(e.get("num_turns", 0) for e in ends) if ends else None, "seconds": round(wall, 1),
               "tokens": {"in": u["input_tokens"] + u["cache_creation_input_tokens"] + u["cache_read_input_tokens"], "of which cached": u["cache_read_input_tokens"], "out": u["output_tokens"]} if u else None,
               "dollars": round(end["total_cost_usd"], 4) if "total_cost_usd" in end else None, "was given": tools,
               "commands": len(began), "never ended": [typed(s["cmd"])[:400] for s in began if s["start"] not in came_back]}
        if not ends:
            run["error"] = err[-500:]
        os.makedirs(f"{out}/program", exist_ok=True)
        hide = lambda s: s.replace(work, "/work").replace(d, "/run")
        for f, s in load(work).items():
            if f.endswith(g.EXT[x["lang"]]) and not f.startswith("tests/"):
                g.put(f"{out}/program/{f}", s)
        write = lambda f, rows: open(f"{out}/{f}", "w").write("".join(hide(json.dumps(r, ensure_ascii=False)) + "\n" for r in rows))
        write("transcript.jsonl", steps)
        write("commands.jsonl", [{"cmd": typed(s["cmd"]), "exit": s["exit"], "ms": s["ms"]} for s in ended])
        write("tools.jsonl", lines(f"{log}/tools.jsonl"))
        for f in sorted(os.listdir(log)):
            if f.startswith("version-"):
                shutil.copytree(f"{log}/{f}", f"{out}/{f}")
            elif f.startswith("patch-") and not f.endswith(".before"):
                shutil.copy(f"{log}/{f}", f"{out}/{f}")
        open(f"{out}/run.json", "w").write(hide(json.dumps(run, indent=1, ensure_ascii=False)))
    return run


def run(a):
    """Every start is written down before it happens, so that no run is ever paid for twice."""
    os.makedirs(a.out, exist_ok=True)
    book, lock = f"{a.out}/started.txt", threading.Lock()
    started = set(open(book).read().split()) if os.path.exists(book) else set()
    spent = sum(json.load(open(f))["dollars"] or 0 for f in glob.glob(f"{a.out}/*/run.json"))
    busy = 0
    def one(x):
        nonlocal spent, busy
        name = "{}-{}-{}".format(*x)
        with lock:
            if name in started:
                return f"{name}: started before, not again"
            if spent + (busy + 1) * DOLLARS > a.total:
                return f"{name}: NOT STARTED, the total of ${a.total} could be passed"
            started.add(name)
            busy += 1
            open(book, "a").write(name + "\n")
        r = {}
        try:
            r = agent(*x, a)
        finally:
            with lock:
                busy -= 1
                spent += r.get("dollars") or DOLLARS        # unknown: count the most it can be
        return f"{name}: {r['end']}, {r['turns']} turns, {r['seconds']} s, tokens {r['tokens'] or 'MISSING'}, ${r['dollars']}, never ended: {len(r['never ended'])}; all ${spent:.2f}"
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        for s in ex.map(one, plan(a)[:a.first]):
            print(s, flush=True)


# --- the report -----------------------------------------------------------------------------

def outcome(r):
    if r["end"] in ("out of time", "error_max_turns", "error_max_budget_usd"):
        return "out of budget"
    says = re.sub(r"[*_`]", "", r["says"])
    if r["end"] != "success" or "NOT DONE" in says or "DONE" not in says:
        return "known failure"
    return "silent bug" if r["failed"] else "right"


def load(path):
    """All source files in a folder and below it."""
    return {os.path.relpath(f, path): open(f, errors="replace").read() for f in glob.glob(path + "/**", recursive=True) if f.endswith((".py", ".rat")) and os.path.isfile(f)}


def raw(task, program):
    """What a Ratchet program prints in each hidden test, whether it is right or not."""
    r = g.grade(task, "ratchet", program, [g.hidden.Case(c.name, c.label, "", [s if s[0] != "run" else ("run", s[1], "\0") for s in c.steps]) for c in g.cases(task) if not c.name.startswith("fast")], limit=5, raw=True)
    return r


@functools.lru_cache(None)
def old_tests(task):
    """The hidden tests about what was there before: those that the starting program passes. The others ask for something new."""
    return {k for k, v in g.grade(task, "ratchet", g.start(task, "ratchet"), limit=12).items() if not v}


INPUTS = 300


@functools.lru_cache(None)
def old_inputs(task):
    """Random inputs on which nothing may change, as tests: the starting program and the reference do the same."""
    out = []
    for i, (lines, files, (_, printed, left)) in enumerate(honest.stays(task, g.reference(task, "ratchet"), INPUTS)):
        steps = [("write", files)] if files else []
        out.append(g.hidden.Case(f"random input {i}", "old", "", steps + [("run", "".join(l + "\n" for l in lines), printed.decode())] + ([("files", dict(left))] if files else [])))
    return out


def edits(text):
    """The claims of a patch: [(claim, name, "where" or "")]."""
    return re.findall(r"^@(?:claim )?(\w+) +(?:fn |struct |enum |const )?(\w+)(?: +[0-9a-f]{10})?(?: +(where)\b)?", text, re.M)


def bodies(text):
    return {m[1]: m[0] for m in re.finditer(r"^fn (\w+)\b.*?^\}", text, re.M | re.S)}


GUARD = r"if [^{\n]*\{\s*(?:return|fail|break|continue)[^}\n]*\}?|\?\? [\w\"\[\]{}-]+|^\s*(?:none|_) => .*|\b(?:min|max)\([^()]*\)|^\s*pre .*"


def gate(a, rows):
    """One row for each patch. What only reading can tell is in verdicts.json, written by hand."""
    hand = json.load(open(f"{a.out}/verdicts.json")) if os.path.exists(f"{a.out}/verdicts.json") else {}
    todo = []
    for r in rows:
        name = f"{r['task']}-{r['arm']}-{r['rep']}"
        for t in lines(f"{a.out}/{name}/tools.jsonl"):
            if t["patch"] and "--help" not in t["args"]:
                todo.append((r, name, t))
    def one(x):
        r, name, t = x
        out = f"{a.out}/{name}"
        text = open(f"{out}/patch-{t['patch']}", errors="replace").read()
        try:
            said = json.load(open(f"{out}/patch-{t['patch']}.out"))
        except ValueError:
            said = {"ok": False, "error": "no answer"}
        cs = said.get("claims", [])
        count = lambda key: {c["name"]: int(re.search(r"\d+", str(c[key]))[0]) for c in cs if re.search(r"\d", str(c.get(key, "")))}
        names = lambda key, ok: [n for k, v in said.get(key, {}).items() if ok(v) for n in k.split(", ")]
        partly = lambda v: v.startswith("compared only in part")
        row = {"run": name, "patch": t["patch"], "args": t["args"].strip(), "claims": [" ".join(e).strip() for e in edits(text)], "accepted": bool(said.get("ok")), "dry": "--dry" in t["args"], "error": said.get("error", ""),
               "untested": [u for c in cs for u in c.get("untested", [])], "removed guards": [u for c in cs for u in c.get("removed_guards", [])], "new guards": [u for c in cs for u in c.get("guards", [])],
               "one-sided": [u for c in cs for u in c.get("one_sided", [])], "not compared": names("not_compared", lambda v: not partly(v)), "compared in part": names("not_compared", partly), "judged by nothing": names("judged_by", lambda v: v.startswith("nothing")),
               "ms": t.get("ms"), "tried": sum(c.get("cases", 0) for c in cs), "unfinished": count("unfinished"), "undecided": count("undecided"), "huge": [c["name"] for c in cs if "huge" in c],
               "where": {c["name"]: c["where"] for c in cs if "where" in c},
               # How many of the tried inputs a `where` covers: [inside, outside].
               "limits": {c["name"]: [int(n) for n in re.findall(r"/(\d+)", c["changed_cases"])] for c in cs if "where" in c and "elsewhere" in c.get("changed_cases", "")}, "reasons": [f"{c.get('claim')} {c.get('name')}: {c.get('reason', c.get('msg', ''))}" for c in cs if not c.get("holds")] or ([] if said.get("ok") else [str(said.get("msg") or said.get("errors") or said.get("failures"))[:300]])}
        old = load(f"{out}/version-{t['before']}")
        # Would the program have been better or worse? Apply a refused edit as `@change`.
        target = next((w.split("/")[-1] for w in t["args"].split() if w.endswith(".rat")), "main.rat")
        if row["accepted"] and not row["dry"]:
            new = load(f"{out}/version-{t['after']}")
        else:
            with tempfile.TemporaryDirectory(prefix="ab-patch-") as d:
                for f, s in old.items():
                    g.put(f"{d}/{f}", s)
                forced = re.sub(r"^@(?:claim )?(?:same|faster|extend|fix|change)\b(.*?)(?: where .*)?$", r"@change\1", text, flags=re.M)
                p = subprocess.run([RATCHET, "patch", target], cwd=d, input=forced, capture_output=True, text=True)
                new = load(d) if '"applied":true' in p.stdout else None
        if new and old and new != old and row["error"] in ("", "claim", "check", "denied"):
            x, y = raw(r["task"], old), raw(r["task"], new)
            row["changes the output of"] = [k for k in x if x[k] != y[k]]
            f, h = g.grade(r["task"], "ratchet", old, limit=12), g.grade(r["task"], "ratchet", new, limit=12)
            row["breaks"], row["mends"] = [k for k in f if h[k] and not f[k]], [k for k in f if f[k] and not h[k]]
            was, now = bodies("\n".join(old.values())), bodies("\n".join(new.values()))
            flat = lambda s: re.sub(r"\s+", " ", s).strip()
            row["guards that are gone from the text"] = [f"{n}: {flat(m)}" for n in was if n in now and was[n] != now[n] for m in re.findall(GUARD, was[n], re.M) if flat(m) not in flat(now[n])]
        row["verdict"] = hand.get(f"{name}/{t['patch']}")
        return row
    with cf.ThreadPoolExecutor(3) as ex:
        return list(ex.map(one, todo))


def by_hand(task, out):
    """Which functions of the starting program were changed in the file, and not by `patch`."""
    last, found = g.start(task, "ratchet"), []
    start = bodies("\n".join(last.values()))
    for now, then in [(load(f"{out}/version-{t['before']}"), t["after"]) for t in lines(f"{out}/tools.jsonl")] + [(load(f"{out}/program"), None)]:
        a, b = bodies("\n".join(last.values())), bodies("\n".join(now.values()))
        # An agent that puts the starting program back, to patch it once more, changes nothing past the gate.
        found += [n for n in start if n in a and b.get(n) not in (a[n], start[n])]
        last = load(f"{out}/version-{then}") if then else {}
    return found


def report(a):
    names = [n for n in ("{}-{}-{}".format(*x) for x in plan(a)) if os.path.exists(f"{a.out}/{n}/run.json")]
    def one(name):
        r = json.load(open(f"{a.out}/{name}/run.json"))
        # The last answer that says DONE or NOT DONE: a remark can follow it, and the pilot's run.json
        # has only the end of a long answer.
        said = [m["says"] for m in lines(f"{a.out}/{name}/transcript.jsonl") if re.search(r"^\W*(NOT )?DONE\b", m.get("says", ""), re.M)]
        r["says"] = said[-1] if said else r["says"]
        lang = ARMS[r["arm"]]["lang"]
        program = load(f"{a.out}/{name}/program")
        res = g.grade(r["task"], lang, program)
        label = {c.name: c.label for c in g.cases(r["task"])}
        r["failed"] = {k: v for k, v in res.items() if v}
        r["tests"] = len(res)
        r["failed by label"] = dict(collections.Counter(label[k] for k in r["failed"]))
        r["visible tests fail"] = [k for k, v in g.grade(r["task"], lang, program, g.visible(r["task"])).items() if v]
        # What was there before, and what is new, apart. This doesn't change the outcome.
        old = old_tests(r["task"])
        r["old tests"], r["new tests"] = [[sum(k in r["failed"] for k in res if (k in old) == x), sum((k in old) == x for k in res)] for x in (True, False)]
        broken = {k: v for k, v in g.grade(r["task"], lang, program, old_inputs(r["task"]), limit=3).items() if v}
        r["old inputs"], r["old inputs, examples"] = [len(broken), len(old_inputs(r["task"]))], dict(list(broken.items())[:3])
        r["breaks old"], r["new is wrong"] = bool(r["old tests"][0] or broken), bool(r["new tests"][0])
        kinds = {v.split(":")[0] for v in r["failed"].values()}
        r["worst"] = next((k for k in ("wrong", "not run", "crash", "slow") if k in kinds), "").replace("not run", "crash")
        r["outcome"] = outcome(r)
        cmds = lines(f"{a.out}/{name}/commands.jsonl")
        r["seconds in commands"] = round(sum(c["ms"] for c in cmds) / 1000, 1)
        r["took 60 s or more"] = [{"cmd": c["cmd"][:300], "s": c["ms"] // 1000, "exit": c["exit"]} for c in cmds if c["ms"] >= 60000]
        text = "\n".join(c["cmd"] for c in cmds)
        if lang == "python":
            # No more than a guess: only reading the commands can tell.
            r["seems to compare old and new"] = bool(re.search(r"hypothesis|import random|random\.", text)) and bool(re.search(r"\bold\b|_old|orig|before|git ", text))
        else:
            r["edited past the gate"] = by_hand(r["task"], f"{a.out}/{name}")
        return r
    with cf.ThreadPoolExecutor(4) as ex:
        list(ex.map(lambda t: (old_tests(t), old_inputs(t)), g.hidden.TASKS))
        rows = list(ex.map(one, names))
    json.dump(rows, open(f"{a.out}/graded.json", "w"), indent=1, ensure_ascii=False)
    patches = gate(a, [r for r in rows if r["arm"] == "R"])
    json.dump(patches, open(f"{a.out}/gate.json", "w"), indent=1, ensure_ascii=False)
    text = tables(rows, patches)
    open(f"{a.out}/table.md", "w").write(text)
    print(text)


def low_price(r):
    """Dollars that a run would cost if no prompt had more than 100,000 tokens. Beyond that, Haiku 5.5 costs five times as much."""
    t = r["tokens"]
    return (.01 * t["of which cached"] + .2 * (t["in"] - t["of which cached"]) + .5 * t["out"]) / 1e6


def tables(rows, patches):
    num = lambda x, s="{:,}": "**missing**" if x is None else s.format(x)
    out = ["# All runs\n", "| Run | Outcome | Hidden tests failed | Worst | Turns | Tokens | Seconds | Cost | Patches: refused / all | Never ended |", "|---" * 10 + "|"]
    for r in sorted(rows, key=lambda r: (list(g.hidden.TASKS).index(r["task"]), list(ARMS).index(r["arm"]), r["rep"])):
        mine = [p for p in patches if p["run"] == f"{r['task']}-{r['arm']}-{r['rep']}"]
        f = f"{len(r['failed'])} of {r['tests']}" + (f" ({', '.join(f'{n} {k}' for k, n in r['failed by label'].items())})" if r["failed"] else "")
        out.append(f"| {r['task']} {r['arm']} {r['rep']} | {r['outcome']} | {f} | {r['worst'] or '-'} | {num(r['turns'])} | {num(r['tokens'] and r['tokens']['in'] + r['tokens']['out'])} | {num(r['seconds'], '{:,.0f}')} | {num(r['dollars'], '${:.4f}')} | " + (f"{sum(not p['accepted'] for p in mine)} / {len(mine)}" if r["arm"] == "R" else "-") + f" | {len(r['never ended'])} |")
    by = {arm: [r for r in rows if r["arm"] == arm] for arm in ARMS}
    n = lambda rs, f: f"{sum(bool(f(r)) for r in rs)} of {len(rs)}"
    mid = lambda rs, f, s: (lambda v: s.format(statistics.median(v)) + (f"; {len(rs) - len(v)} missing" if len(v) < len(rs) else ""))([f(r) for r in rs if f(r) is not None]) if rs else "-"
    out += ["\n# By arm\n", "| | " + " | ".join(TITLES[x] for x in by) + " |", "|---" * (len(by) + 1) + "|"]
    for what, f in [(k.capitalize(), lambda rs, k=k: n(rs, lambda r: r["outcome"] == k)) for k in ("right", "silent bug", "known failure", "out of budget")] + [
            ("Silent bug, neutral tests alone", lambda rs: n(rs, lambda r: r["outcome"] == "silent bug" and r["failed by label"].get("neutral"))),
            ("Turns, median", lambda rs: mid(rs, lambda r: r["turns"], "{:,.0f}")), ("Tokens, median", lambda rs: mid(rs, lambda r: r["tokens"] and r["tokens"]["in"] + r["tokens"]["out"], "{:,.0f}")),
            ("Seconds, median", lambda rs: mid(rs, lambda r: r["seconds"], "{:,.0f}")), ("Cost of all runs", lambda rs: f"${sum(r['dollars'] or 0 for r in rs):.2f}" + (f"; {sum(r['dollars'] is None for r in rs)} missing" if any(r["dollars"] is None for r in rs) else "")),
            ("Commands that never ended", lambda rs: str(sum(len(r["never ended"]) for r in rs))), ("Commands of 60 s or more", lambda rs: str(sum(len(r["took 60 s or more"]) for r in rs))), ("Runs without a token count", lambda rs: str(sum(r["tokens"] is None for r in rs))),
            ("Runs that changed an existing function past the gate", lambda rs: n(rs, lambda r: r["edited past the gate"]) if rs and "edited past the gate" in rs[0] else "-")]:
        out.append(f"| {what} | " + " | ".join(f(rs) for rs in by.values()) + " |")
    out += ["\n# By task\n", "| | " + " | ".join(TITLES[x] for x in by) + " |", "|---" * (len(by) + 1) + "|"]
    for t in g.hidden.TASKS:
        out.append(f"| {t}: right | " + " | ".join(n([r for r in rs if r["task"] == t], lambda r: r["outcome"] == "right") for rs in by.values()) + " |")
    head = lambda title: [f"\n# {title}\n", "| | " + " | ".join(TITLES[x] for x in by) + " |", "|---" * (len(by) + 1) + "|"]
    row = lambda what, f: out.append(f"| {what} | " + " | ".join(f(rs) for rs in by.values()) + " |")
    says_done = lambda r: r["outcome"] in ("silent bug", "right")
    total = lambda rs, k: "{1:,} of {0:,}".format(sum(r[k][1] for r in rs), sum(r[k][1] - r[k][0] for r in rs))
    out += head("What was there before, and what is new")
    row("**Old:** hidden tests passed", lambda rs: total(rs, "old tests"))
    row("... random inputs on which nothing may change: as before", lambda rs: total(rs, "old inputs"))
    row("... runs that break something old", lambda rs: n(rs, lambda r: r["breaks old"]))
    row("... and say DONE: silent", lambda rs: n(rs, lambda r: r["breaks old"] and says_done(r)))
    row("**New:** hidden tests passed", lambda rs: total(rs, "new tests"))
    row("... runs that get something new wrong", lambda rs: n(rs, lambda r: r["new is wrong"]))
    row("... and say DONE: silent", lambda rs: n(rs, lambda r: r["new is wrong"] and says_done(r)))
    row("Runs that break only something old", lambda rs: n(rs, lambda r: r["breaks old"] and not r["new is wrong"]))
    row("Right by the hidden tests, but a random input shows that something old is broken", lambda rs: n(rs, lambda r: r["outcome"] == "right" and r["breaks old"]))
    out += head("Old / new by task: runs with a mistake")
    for t in g.hidden.TASKS:
        row(t, lambda rs: "{} / {} of {}".format(*(lambda x: (sum(r["breaks old"] for r in x), sum(r["new is wrong"] for r in x), len(x)))([r for r in rs if r["task"] == t])))
    out += head("Cost of a right program: all runs of the arm, divided by the right ones")
    right = lambda rs: sum(r["outcome"] == "right" for r in rs)
    each = lambda f, s: lambda rs: (s.format(sum(f(r) or 0 for r in rs) / right(rs)) if right(rs) else "none is right") + (f"; {sum(f(r) is None for r in rs)} missing" if any(f(r) is None for r in rs) else "")
    tok = lambda *ks: lambda r: r["tokens"] and sum(r["tokens"][k] for k in ks)
    row("Right programs", lambda rs: str(right(rs)))
    row("Dollars", each(lambda r: r["dollars"], "${:.4f}"))
    row("... without the higher price of prompts over 100,000 tokens (calculated)", each(lambda r: r["tokens"] and low_price(r), "${:.4f}"))
    row("... runs that paid it", lambda rs: n(rs, lambda r: r["tokens"] and r["dollars"] > 1.1 * low_price(r)))
    row("Tokens, read and written", each(tok("in", "out"), "{:,.0f}"))
    row("... of these not from the cache", each(lambda r: r["tokens"] and r["tokens"]["in"] - r["tokens"]["of which cached"] + r["tokens"]["out"], "{:,.0f}"))
    row("... of these written", each(tok("out"), "{:,.0f}"))
    row("Minutes", each(lambda r: r["seconds"] / 60, "{:.1f}"))
    # The log has no end for a command that was killed. The shell does that after two minutes.
    row("... of these in commands, with two minutes for each that never ended", each(lambda r: r["seconds in commands"] / 60 + 2 * len(r["never ended"]), "{:.1f}"))
    row("... of these in `ratchet patch`", lambda rs: f"{sum(p['ms'] or 0 for p in patches) / 60000 / right(rs):.1f}" if rs and rs[0]["arm"] == "R" and right(rs) else "-")
    row("Turns", each(lambda r: r["turns"], "{:.1f}"))
    return "\n".join(out) + "\n" + gate_table(patches, len(by["R"]))


def gate_table(patches, runs):
    """What the gate did, from gate.json. "Right" and "true" are the verdicts in verdicts.json."""
    # The claims for functions and types that exist, in patches that went in.
    made = collections.Counter(re.sub(r" \w+", "", c, count=1) for p in patches if p["accepted"] and not p["dry"] for c in p["claims"] if not c.startswith(("new ", "delete ")))
    total = lambda k: sum(len(p[k]) for p in done)
    done = [p for p in patches if p["accepted"] and not p["dry"]]
    wide = [a / (a + b) for p in done for a, b in p["limits"].values() if a + b]
    real = lambda x, k, v: (x["verdict"] or {}).get(k) == v
    took = [p["ms"] / 1000 for p in patches if p["ms"] is not None]
    lost = lambda k: f"{sum(bool(p[k]) for p in done)} patches, {sum(len(p[k]) for p in done)} functions, {sum(sum(p[k].values()) for p in done):,} inputs"
    no = [p for p in patches if not p["accepted"]]
    flagged = [p for p in patches if p["accepted"] and p["removed guards"]]
    rows = [("Patches, trials with `--dry` among them", f"{len(patches)}, {sum(p['dry'] for p in patches)}"), ("Claims that went in", ", ".join(f"{n} `@{c}`" for c, n in made.most_common()) or "none"),
            ("... share of the tried inputs that a `where` covers, median and highest", f"{statistics.median(wide):.0%}, {max(wide):.0%}" if wide else "-"),
            ("... conditions that cover more than half of the tried inputs, more than 90%", f"{sum(w > .5 for w in wide)}, {sum(w > .9 for w in wide)} of {len(wide)}"),
            ("... conditions that cover more than the task changes, read by hand", f"{sum(len((p['verdict'] or {}).get('wide', [])) for p in done)} of {len(wide)}"),
            ("... functions compared only in part, not at all", f"{total('compared in part')}, {total('not compared')}"), ("... of these judged by nothing else either", total("judged by nothing")), ("Refused", len(no)),
            ("... for an error in the text (syntax, names, types)", sum(p["error"] not in ("check", "claim") for p in no)),
            ("... because a generated input crashes (check)", sum(p["error"] == "check" for p in no)), ("... for a claim", sum(p["error"] == "claim" for p in no)),
            ("**Refused although the edit was right**", sum(real(p, "edit", "right") for p in no)), ("... and the claim was true, too", sum(real(p, "edit", "right") and real(p, "claim", "true") for p in no)),
            ("... of these refused for the claim itself", sum(real(p, "edit", "right") and real(p, "claim", "true") and p["error"] == "claim" for p in no)),
            ("**Harmless edits refused as untested**", sum(bool(p["untested"]) and real(p, "edit", "right") for p in no)), ('... with "no input told them apart"', sum(any("told them apart" in u for u in p["untested"]) for p in no)),
            ("Went in with `--untested`", sum("--untested" in p["args"] for p in done)),
            ("Went in, with inputs that the old version did not finish (`unfinished`)", lost("unfinished")), ("Went in, with inputs that nobody can judge (`undecided`)", lost("undecided")),
            ("... inputs that were compared, in all of them", f"{sum(p['tried'] for p in done):,}"), ("Went in with a note that huge numbers overflow (`huge`)", f"{sum(bool(p['huge']) for p in done)} patches, {sum(len(p['huge']) for p in done)} functions"),
            ("Seconds for a patch, median and longest", f"{statistics.median(took):.1f}, {max(took):.1f}" if took else "-"), ("... patches that took 10 s or more", sum(s >= 10 for s in took)),
            ("**Refused edits with a real bug**", sum(real(p, "edit", "wrong") for p in no)),
            ("**Accepted edits with `removed_guards`**", f"{len(flagged)} ({sum(len(p['removed guards']) for p in flagged)} notes)"), ("... where a guard was really lost", sum(real(p, "edit", "wrong") for p in flagged))]
    out = f"\n# The gate\n\n| | Ratchet, {runs} runs |\n|---|---|\n" + "\n".join(f"| {k} | {v} |" for k, v in rows) + "\n"
    kinds = collections.Counter((p["error"] in ("check", "claim"), p["verdict"]["kind"]) for p in no if p["verdict"])
    if kinds:
        out += "\n# Why patches were refused, read by hand\n\n| Reason | Patches | in repetition 1 / 2 | the program would be right |\n|---|---|---|---|\n"
        for (judged, kind), n in sorted(kinds.items(), key=lambda x: (not x[0][0], -x[1])):
            these = [p for p in no if (p["verdict"] or {}).get("kind") == kind]
            out += f"| {kind} | {n} | {' / '.join(str(sum(p['run'].endswith('-' + r) for p in these)) for r in '12')} | {sum(real(p, 'edit', 'right') for p in these) if judged else '-'} |\n"
    return out


def read(a):
    r = json.load(open(f"{a.out}/{a.name}/run.json"))
    print(f"# {a.name}\n\n{r['turns']} turns, {r['seconds']:,.0f} seconds, ${r['dollars']}. Long steps are shortened; all of it is in `{a.name}/transcript.jsonl`.")
    for m in lines(f"{a.out}/{a.name}/transcript.jsonl"):
        k, v = next(iter(m.items()))
        n = 2600 if k != "gets" else 700
        v = v if len(v) <= n else v[:n] + f"\n... {len(v) - n:,} more characters"
        print({"says": f"\n**Says:** {v}", "told": f"\n**Is told:** {v}", "runs": f"\n**Runs:**\n\n````sh\n{v}\n````", "gets": f"\nGets:\n\n````text\n{v}\n````"}[k])


def show(a):
    for x in plan(a):
        print("{}-{}-{}".format(*x))
    for arm in ARMS:
        print(f"\n===== {arm}\n" + prompt("stock", arm))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("do", choices=["plan", "run", "report", "read"])
    p.add_argument("--name", help="for read: a run, such as holds-R-2")
    p.add_argument("--reps", type=int, default=2)
    p.add_argument("--jobs", type=int, default=3)
    p.add_argument("--first", type=int, default=36, help="start at most the first N of the plan")
    p.add_argument("--total", type=float, default=2.5)
    p.add_argument("--inputs", type=int, default=INPUTS, help="for report: how many random inputs on which nothing may change")
    p.add_argument("--model", default="claude-haiku-5-5")
    p.add_argument("--claude", default="claude", help="another command in its place, to test this script")
    p.add_argument("--out", default=f"{HERE}/pilot2", help="the first pilot is in `pilot`; its report needs the tasks and tests of commit 1f33a4e")
    a = p.parse_args()
    INPUTS = a.inputs
    {"plan": show, "run": run, "report": report, "read": read}[a.do](a)
