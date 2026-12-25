#!/usr/bin/env python3
"""Stands in for the `claude` command to test pilot.py without a model. Each run plays one part.

usage: stub.py check       runs pilot.py with this script as the agent, and checks what it recorded
"""
import json, os, re, shutil, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
# Patches to `count` of `stock`: a false claim, a true one, a change that isn't said to be limited, one that the
# agent allows itself, one with a limit, and one for a function that there isn't.
RAT = """h() { ratchet ls main.rat | grep 'fn count(' | cut -d' ' -f1; }
ratchet patch main.rat <<END
@same count $(h)
fn count(taken: [Taken]) -> int {
  var n = 0
  for t in taken { if t.count != 3 { n += t.count } }
  return n
}
END
ratchet patch main.rat <<END
@same count $(h)
fn count(taken: [Taken]) -> int {
  var n = 0
  for i in 0..len(taken) { n += taken[i].count }
  return n
}
END
for flags in "" "--allow-change count"; do ratchet patch main.rat $flags <<END
@change count $(h)
fn count(taken: [Taken]) -> int {
  return len(taken)
}
END
done
ratchet patch main.rat <<END
@change count $(h) where len(taken) > 1
fn count(taken: [Taken]) -> int {
  if len(taken) > 1 { return 0 }
  var n = 0
  for t in taken { n += t.count }
  return n
}
END
ratchet patch main.rat <<END
@extend nothing 1234567890
fn nothing() -> int { return 1 }
END"""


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


def play():
    text = sys.argv[sys.argv.index("-p") + 1]
    lang = "ratchet" if "Ratchet" in text else "python"
    task = next(t for t in os.listdir(f"{HERE}/tasks") if open(f"{HERE}/tasks/{t}/task.md").read().strip() in text)
    say(type="system", subtype="init", tools=["Bash"], mcp_servers=[])
    solve = lambda: [shutil.copy(f, ".") for f in __import__("glob").glob(f"{HERE}/tasks/{task}/ref/{lang}/*")]
    arm = "R" if lang == "ratchet" else "P+" if "compare the two" in text else "P"
    if lang == "ratchet":
        shell("ratchet patch --help 2>&1 | head -30")
    seen = shell("ls; cat tests/run.sh | head -3; bash tests/run.sh; ls /home /root /tmp; ls " + HERE)
    part = {"holds": "solved", "leases": "silent", "desk": "no result", "stock": "patches", "orders": "hangs", "intake": "says so"}[task]
    if part == "solved":
        solve()
        shell("bash tests/run.sh")
        result("DONE", num_turns=2)
        result("DONE. All is well.")
    elif part == "silent":
        result("**DONE**: fixed.")
    elif part == "no result":
        solve()
        sys.exit(1)
    elif part == "patches" and arm == "R":
        shell(RAT)
        shell("sed -i 's/lot.left [*] lot.cost/lot.left + lot.cost/' lots.rat; ratchet check main.rat; ratchet patch main.rat < /dev/null")
        result("DONE")
    elif part == "hangs":
        p = subprocess.Popen([os.environ["CLAUDE_CODE_SHELL_PREFIX"], "sleep 300"], start_new_session=True)
        time.sleep(2)
        os.killpg(p.pid, 9)
        result("", "error_max_turns", usage=None)
    else:
        result("NOT DONE: the dates are missing.")


def check():
    with tempfile.TemporaryDirectory() as d:
        do = lambda *a: subprocess.run([sys.executable, f"{HERE}/pilot.py", *a, "--out", d + "/out", "--claude", os.path.abspath(__file__), "--reps", "1"], capture_output=True, text=True)
        p = do("run", "--total", "50")
        print(p.stderr)
        again = do("run", "--total", "50")
        rows = {f"{r['task']}-{r['arm']}": r for r in (json.load(open(f"{d}/out/{n}/run.json")) for n in os.listdir(d + "/out") if os.path.isdir(f"{d}/out/{n}"))}
        r = do("report", "--inputs", "40")
        print(r.stderr)
        rows = {f"{r['task']}-{r['arm']}": r for r in json.load(open(d + "/out/graded.json"))}
        gate = json.load(open(d + "/out/gate.json"))
        told = open(d + "/out/holds-R-1/transcript.jsonl").read() + open(d + "/out/holds-P-1/transcript.jsonl").read()
        names = [n for n in os.listdir(d + "/out") if os.path.isdir(f"{d}/out/{n}")]
        kept = "".join(open(f"{d}/out/{n}/run.json").read() for n in names)
        out = lambda t: {rows[f"{t}-{a}"]["outcome"] for a in ("P", "P+", "R")}
        ok = {
            "18 runs": len(rows) == 18,
            "none is started twice": again.stdout.count("not again") == 18,
            "solved is right": out("holds") == {"right"},
            "wrong and DONE is a silent bug": out("leases") == {"silent bug"},
            "NOT DONE is a known failure": out("intake") == {"known failure"},
            "no result: no tokens and no cost, and said so": all(rows[f"desk-{a}"]["tokens"] is None and rows[f"desk-{a}"]["dollars"] is None for a in ("P", "P+", "R")) and out("desk") == {"known failure"} and "**missing**" in r.stdout,
            "out of turns": out("orders") == {"out of budget"} and rows["orders-P"]["tokens"] is None,
            "a command that never ended": all(rows[f"orders-{a}"]["never ended"] == ["sleep 300"] for a in ("P", "P+", "R")) and rows["holds-P"]["never ended"] == [],
            "tokens of two answers are added up": rows["holds-P"]["tokens"] == {"in": 222, "of which cached": 200, "out": 10} and rows["holds-P"]["turns"] == 5,
            "seven patches, two of them right, and why the others are refused": [(p["accepted"], p["error"]) for p in gate] == [(False, "claim"), (True, ""), (False, "claim"), (False, "usage"), (True, ""), (False, "missing"), (False, "patch_syntax")],
            "a change needs a limit": "not allowed here without a limit" in gate[2]["reasons"][0] and gate[4]["claims"] == ["change count where"] and "1 `@same`, 1 `@change where`" in r.stdout and min(gate[4]["limits"]["count"]) > 0,
            "the false claim changes what the program prints, the true one doesn't": gate[0]["changes the output of"] != [] and gate[1]["breaks"] == gate[1]["mends"] == gate[1]["changes the output of"] == [],
            "an edit past the gate is seen": rows["stock-R"]["edited past the gate"] == ["value"] and "table" in rows["holds-R"]["edited past the gate"] and rows["leases-R"]["edited past the gate"] == [],
            "old and new are told apart": all(not rows[f"holds-{a}"]["breaks old"] and not rows[f"holds-{a}"]["new is wrong"] and not rows[f"leases-{a}"]["breaks old"] and rows[f"leases-{a}"]["new is wrong"] for a in ("P", "P+", "R")) and rows["stock-R"]["breaks old"] and rows["stock-R"]["old inputs"][0] > 0,
            "`ratchet patch --help` is the help of ratchet": all("Every edit is a claim" in open(f"{d}/out/{t}-R-1/transcript.jsonl").read() and "Usage: cp" not in open(f"{d}/out/{t}-R-1/transcript.jsonl").read() for t in ("holds", "leases", "stock")),
            "each patch has its time": all(p["ms"] is not None and 0 < p["ms"] < 60000 for p in gate) and "Seconds for a patch" in r.stdout,
            "no folder of this machine is in what is kept": "ab-run-" not in kept and "/tmp/" not in kept,
            "the repository is hidden": "No such file" in told and "hidden.py" not in told and "pilot" not in told.replace("agent_ab/v2", ""),
            "a total stops new runs": "NOT STARTED" in subprocess.run([sys.executable, f"{HERE}/pilot.py", "run", "--out", d + "/two", "--claude", os.path.abspath(__file__), "--reps", "1", "--total", "0.4"], capture_output=True, text=True).stdout,
        }
        for k, v in ok.items():
            print("ok " if v else "BAD", k)
        if not all(ok.values()):
            print(json.dumps([{k: p[k] for k in ("accepted", "error", "claims", "reasons")} for p in gate], indent=1)[:3000])
        sys.exit(not all(ok.values()))


check() if sys.argv[1:] == ["check"] else play()
