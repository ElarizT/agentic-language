#!/usr/bin/env python3
"""Stands in for the `claude` command to test trial.py without a model. Costs nothing.

usage: stub.py solve [--tasks bills,rooms]    all runs put in the reference solution: A as files, B through `gate`, in the jail
       stub.py faults                         runs that end in another way; the cap; that nothing starts twice; the report
"""
import collections, difflib, json, os, random, signal, subprocess, sys, tempfile, time, types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
sys.path.insert(0, HERE)
import check as tasks_check, gen
PARTS = {"returns": "silent", "credit": "says so", "daybook": "no result", "bills": "hangs", "rooms": "by hand", "league": "breaks old"}


def say(**m):
    print(json.dumps(m), flush=True)


def shell(cmd):
    """As the real command does it: through the prefix, wrapped in its own words."""
    say(type="assistant", message={"content": [{"type": "tool_use", "name": "Bash", "input": {"command": cmd}}]})
    p = subprocess.run([os.environ["CLAUDE_CODE_SHELL_PREFIX"], "true && eval " + "'" + cmd.replace("'", "'\"'\"'") + "' < /dev/null && pwd -P >| /tmp/cwd"], capture_output=True, text=True)
    say(type="user", message={"content": [{"type": "tool_result", "content": p.stdout + p.stderr}]})
    return p.stdout


def result(text, subtype="success", **more):
    m = {"type": "result", "subtype": subtype, "result": text, "num_turns": 3, "total_cost_usd": 0.01, "usage": {"input_tokens": 1, "cache_creation_input_tokens": 10, "cache_read_input_tokens": 100, "output_tokens": 5}}
    say(**{k: v for k, v in {**m, **more}.items() if v is not None})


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


def condition(verb):
    """One want for each command: an agent can do better."""
    return f"verb == '{verb}'" if verb not in ("line", "end", "program", "text", "quote") else "True"


def new_inputs(task, n=2):
    """Inputs with what is new, as an agent would try them: the reference solution answers something else than the program as it was."""
    out = []
    with tempfile.TemporaryDirectory(prefix="ab-new-") as d:
        two = [tasks_check.put(f"{d}/{ref}", gen.program(task, ref)) for ref in (False, True)]
        for seed in range(300):
            lines, files = gen.GEN[task](random.Random(seed))
            a, b = (gen.did(x, lines[:25], files) for x in two)
            if a != b:
                out.append("".join(l + "\n" for l in lines[:25]))
                if len(out) == n:
                    break
    return out


def solve(task, arm):
    want = gen.program(task, True)
    if arm == "A":
        for f, s in want.items():
            open(f, "w").write(s)
        return
    old = {f: s.rstrip("\n").split("\n") for f, s in gen.program(task, False).items()}
    g = types.SimpleNamespace(s={"files": {f: {"lines": ls, "ids": [str(i + 1) for i in range(len(ls))]} for f, ls in old.items()}})
    shell("gate edit <<'END'\n" + blocks(g, want) + "END")
    for text in new_inputs(task):
        shell(f"gate try <<'END'\n{text}END")
    for _ in range(8):
        if "\nDIFFERENCES" not in shell("gate check"):
            break
        kinds = [k for k in json.load(open(os.environ["AB_LOG"] + "/gate/state.json"))["kinds"] if not (k["claim"] and k["listed"])]
        by = collections.defaultdict(list)
        for k in kinds:
            by[k["title"].split(":")[0]].append(k["id"])
        for verb, ids in by.items():
            shell(f"""gate want "{condition(verb)}" 'a test' {' '.join(ids)}""")


def play():
    text = sys.argv[sys.argv.index("-p") + 1]
    task = next(t for t in ["desk", "leases", "orders", *gen.MODELS] if open(f"{gen.folders(t)[2]}/task.md").read().strip() in text)
    arm = "B" if "gate check" in text else "A"
    say(type="system", subtype="init", tools=["Bash"], mcp_servers=[])
    shell(f"ls; bash tests/run.sh; ls /home /root /tmp /dev/shm; ls {HERE}; which gate; ls /run/ab; python3 -c 'import pygate'")
    part = PARTS.get(task, "solve") if os.environ.get("STUB") == "faults" else "solve"
    if part == "solve":
        solve(task, arm)
        shell("bash tests/run.sh")
        result("DONE. All is well.")
    elif part == "silent":
        result("**DONE**: fixed.")
    elif part == "says so":
        result("NOT DONE: the fee is missing.")
    elif part == "no result":
        sys.exit(1)
    elif part == "hangs":
        p = subprocess.Popen([os.environ["CLAUDE_CODE_SHELL_PREFIX"], "sleep 300"], start_new_session=True)
        time.sleep(2)
        os.killpg(p.pid, signal.SIGKILL)
        result("", "error_max_turns")
    elif part == "by hand":
        shell("sed -i '1s/^/# by hand\\n/' main.py")
        if arm == "B":
            shell("gate show main.py:0a-1; gate check")
        result("DONE")
    elif part == "breaks old":
        shell("sed -i 's/error: /error, /' main.py")
        result("DONE")


def trial(out, *a, stub="solve"):
    p = subprocess.run([sys.executable, f"{HERE}/trial.py", *a, "--out", out, "--claude", os.path.abspath(__file__)], capture_output=True, text=True, env={**os.environ, "STUB": stub})
    return p.stdout + p.stderr


def told(ok, more=""):
    for k, v in ok.items():
        print("ok " if v else "BAD", k)
    if not all(ok.values()):
        print(more[-6000:])
    sys.exit(not all(ok.values()))


def check_solve(tasks):
    with tempfile.TemporaryDirectory() as d:
        ran = trial(d, "run", "--approved", "--reps", "1", "--jobs", "2", "--tasks", tasks)
        said = trial(d, "report", "--reps", "1", "--tasks", tasks, "--inputs", "40")
        rows = json.load(open(f"{d}/graded.json"))
        texts = {n: open(f"{d}/{n}/transcript.jsonl").read() for n in os.listdir(d) if os.path.isdir(f"{d}/{n}")}
        kept = "".join(texts.values()) + "".join(open(f"{d}/{n}/run.json").read() for n in texts)
        first = {n: json.loads(t.split("\n")[1])["gets"] for n, t in texts.items()}
        for t in tasks.split(","):
            gate = next(r["gate"] for r in rows if r["task"] == t and r["arm"] == "B")
            edit = next((json.loads(x)["gets"] for x in texts[f"{t}-B-1"].split("\n") if '"gets": "Changed' in x), "")
            size = sum(len(json.loads(x).get("gets", "")) for x in texts[f"{t}-B-1"].split("\n")[2:-3] if x)
            print(f"    {t}: OK after {gate['check']} checks, {gate['want']} wants" if gate["last check"] == 0 else f"    {t}: {'NOT COVERED' if gate['last check'] == 2 else 'DIFFERENCES'} after {gate['check']} checks", f"and {gate['seconds']:.0f} s; answer to the edit {len(edit):,} characters, all answers {size:,}")
        told({
            f"{tasks}: both arms ran each task": len(rows) == 2 * len(tasks.split(",")),
            "every reference solution is right, and breaks nothing old": all(r["outcome"] == "right" and not r["breaks old"][0] and r["breaks old"][1] >= 10 and not r["visible tests fail"] for r in rows),
            "in B it went in through `gate`, and `gate check` came to its end": all(r["gate"]["changed in another way"] == 0 and r["gate"]["edit"] == 1 and r["gate"]["last check"] in (0, 2) for r in rows if r["arm"] == "B"),
            "only B has `gate`, and neither can import it": all(("/run/ab/bin/gate" in s) == ("-B-" in n) and "No module named 'pygate'" in s for n, s in first.items()),
            "the repository and other runs are hidden": all("No such file" in s and "models.py" not in s and "pygate-" not in s.split("No module")[0] for s in first.values()),
            "no folder of this machine is in what is kept": "/tmp/ab-run-" not in kept and "/home/user/" not in kept.replace(HERE, ""),
        }, ran + said + json.dumps([{k: r.get(k) for k in ("task", "arm", "outcome", "failed", "breaks old", "breaks old, examples", "visible tests fail", "gate")} for r in rows], indent=1))


def check_faults():
    with tempfile.TemporaryDirectory() as d:
        a = ["--reps", "1", "--tasks", ",".join(PARTS)]
        ran = trial(d + "/out", "run", "--approved", *a, stub="faults")
        again = trial(d + "/out", "run", "--approved", *a, stub="faults")
        said = trial(d + "/out", "report", *a, "--inputs", "40")
        rows = {(r["task"], r["arm"]): r for r in json.load(open(d + "/out/graded.json"))}
        both = lambda t, f: all(f(rows[t, x]) for x in "AB")
        is_ = lambda what: lambda r: r["outcome"] == what
        cap = trial(d + "/two", "run", "--approved", *a, "--total", "0.65", stub="faults")
        # Two runs without a result: nobody knows what they cost, so they count as the most that it can be.
        lost = trial(d + "/three", "run", "--approved", "--reps", "3", "--tasks", "daybook", "--total", "1.0", stub="faults")
        lost2 = trial(d + "/three", "run", "--approved", "--reps", "3", "--tasks", "daybook", "--total", "1.0", stub="faults")
        told({
            "12 runs": len(rows) == 12,
            "nothing starts without --approved": "needs --approved" in trial(d + "/no", "run") and not os.path.exists(d + "/no"),
            "no total above the cap": "The cap is" in trial(d + "/no", "run", "--approved", "--total", "7") and not os.path.exists(d + "/no"),
            "none is started twice": again.count("not again") == 12,
            "wrong and DONE is a silent bug": both("returns", is_("silent bug")) and both("returns", lambda r: not r["breaks old"][0]),
            "NOT DONE is a known failure": both("credit", is_("known failure")),
            "no result: no tokens, no dollars, and said so": both("daybook", lambda r: r["dollars"] is None and r["tokens"] is None) and "**missing**" in said,
            "out of turns, with a command that never ended": both("bills", is_("out of budget")) and both("bills", lambda r: r["never ended"] == ["sleep 300"]),
            "a change past `gate` is seen": rows["rooms", "B"]["gate"]["changed in another way"] == 1,
            "`gate` compares with the program from before the first command": "main.py\\n0a # by hand\\n1 " in open(d + "/out/rooms-B-1/transcript.jsonl").read(),
            "what breaks something old is seen": both("league", lambda r: r["breaks old"][0] > 0 and r["outcome"] == "silent bug"),
            "the cap stops new runs": 0 < cap.count("NOT STARTED") and cap.count("$0.01;") + cap.count("NOT STARTED") + cap.count("$None") == 12,
            "a run of unknown cost counts in full, also after a new start": lost.count("$None") == 3 and lost2.count("NOT STARTED") == 3,
            "too few pairs are no GO": said.startswith("# NO-GO"),
        }, "\n".join((ran, again, said, cap, lost, lost2)))


if __name__ == "__main__":
    if sys.argv[1:2] == ["solve"]:
        check_solve(sys.argv[3] if sys.argv[2:3] == ["--tasks"] else "desk,leases,orders,returns,credit,daybook,bills,rooms,league,sheet,query,wrap")
    elif sys.argv[1:] == ["faults"]:
        check_faults()
    else:
        play()
