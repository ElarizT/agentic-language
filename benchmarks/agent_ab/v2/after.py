#!/usr/bin/env python3
"""What only pilot 2 can be asked, once its runs are there. No model.

usage: after.py refused    what would each refused edit have done? The hidden tests and 300 old inputs decide
       after.py causes     repair the one mistake in each program that failed: does it pass everything then?
       after.py planted    the mistakes of the Python runs, put into patches for Ratchet: does the gate see them?
"""
import concurrent.futures as cf, json, re, shutil, subprocess, sys, tempfile

sys.dont_write_bytecode = True
import grade as g
import honest
import pilot as p

OUT = f"{p.HERE}/pilot2"


def swap(program, file, *pairs):
    for a, b in pairs:
        assert program[file].count(a) == 1, (file, a)
        program[file] = program[file].replace(a, b)
    return program


def judge(task, lang, program):
    """The hidden tests that fail, and on how many old inputs something is different."""
    failed = [k for k, v in g.grade(task, lang, program, limit=12).items() if v]
    old = g.grade(task, lang, program, p.old_inputs(task), limit=3)
    return f"hidden tests failed: {len(failed)}{' ' + str(failed[:4]) if failed else ''}, old inputs broken: {sum(map(bool, old.values()))} of {len(old)}"


def submit(run, patch, text, *flags, force=False):
    """The patch, for the version that the agent had. Gives the answer and the program."""
    t = next(t for t in p.lines(f"{OUT}/{run}/tools.jsonl") if t["patch"] == patch)
    target = next((w.split("/")[-1] for w in t["args"].split() if w.endswith(".rat")), "main.rat")
    flags = list(flags) + (["--untested"] if force or "--untested" in t["args"] else [])
    with tempfile.TemporaryDirectory(prefix="ab-after-") as d:
        for f, s in p.load(f"{OUT}/{run}/version-{t['before']}").items():
            g.put(f"{d}/{f}", s)
        shutil.copytree(f"{g.HERE}/tasks/{run.split('-')[0]}/tests", f"{d}/tests")     # the gate runs them, too
        said = json.loads(subprocess.run([g.RATCHET, "patch", target, *flags], cwd=d, input=text, capture_output=True, text=True).stdout)
        return said, p.load(d)


def patches():
    return json.load(open(f"{OUT}/gate.json"))


def text_of(x):
    return open(f"{OUT}/{x['run']}/patch-{x['patch']}", errors="replace").read()


def refused():
    def one(x):
        forced = re.sub(r"^@(?:claim )?(?:same|faster|extend|fix|change)\b(.*?)(?: where .*)?$", r"@change\1", text_of(x), flags=re.M)
        for effort in "01":         # a crash on a generated input refuses it even so; with fewer inputs there may be none
            said, program = submit(x["run"], x["patch"], forced, "--effort", effort, force=True)
            if said.get("applied"):
                return x, judge(x["run"].split("-")[0], "ratchet", program)
        return x, "can't be applied"
    with cf.ThreadPoolExecutor(4) as ex:
        for x, said in ex.map(one, [x for x in patches() if x["error"] in ("claim", "check")]):
            print(f"{x['run']}/{x['patch']} {x['error']}: {said}", flush=True)


def causes():
    load = lambda run: p.load(f"{OUT}/{run}/program")
    digit = ("if len(args) == 2 and (len", 'if verb == "add" and len(args) == 2 and (len')
    # The due time of a ticket is worked out from where it was set, not from where its owner changed.
    since = [('    person: str             # who has it; "" is nobody\n', '    person: str             # who has it; "" is nobody\n    start: int = 0\n    rest: int = 0\n'),
             ("return self.hours.after(k.since, k.limit - k.used)", "return self.hours.after(k.start, k.rest)"), ('Ticket(name, limit, 0, t, "")', 'Ticket(name, limit, 0, t, "", t, limit)'),
             ('        k.since = t\n        return f"due', '        k.since = k.start = t\n        k.rest = k.limit - k.used\n        return f"due')]
    # New hours don't move a due time that has passed.
    call = 'self.reschedule()\n        return "ok"\n\n    def '
    passed = [(call + "close_day", call.replace("()", "(e.time)") + "close_day"), (call + "resch", call.replace("()", "(e.time)") + "resch"), ("def reschedule(self)", "def reschedule(self, t: int)"),
              ("if k.since is not None:\n                k.due = self.hours.after(k.since", "if k.since is not None and k.due > t:\n                k.due = self.hours.after(k.since")]
    closed = ('    d.hours.closed[day] = true\n    return "ok"', '    d.hours.closed[day] = true\n    for name, k in d.tickets { if k.due > t { d.tickets[name] = redo(d.hours, k) } }\n    return "ok"')
    hours = ("for name, k in d.tickets { d.tickets[name] = redo(h, k) }", "for name, k in d.tickets { if k.due > t { d.tickets[name] = redo(h, k) } }")
    r1 = load("desk-R-1")
    r1["main.rat"] = r1["main.rat"].replace("fn refresh(mut d: Desk)", "fn refresh(mut d: Desk, t: int)").replace("refresh(mut d)", "refresh(mut d, e.time)")
    for run, program in [("leases-P-1", swap(load("leases-P-1"), "event.py", digit)), ("leases-P-2", swap(load("leases-P-2"), "event.py", digit)), ("desk-P-1", swap(load("desk-P-1"), "desk.py", *since)), ("desk-P+-2", swap(load("desk-P+-2"), "desk.py", *passed)),
                         ("desk-R-1", swap(r1, "main.rat", ("        j.due = after(d.hours, since, j.limit - j.used)", "        if k.due > t { j.due = after(d.hours, since, j.limit - j.used) }"))),
                         ("desk-R-2", swap(load("desk-R-2"), "main.rat", closed)), ("desk-R-2", swap(load("desk-R-2"), "main.rat", closed, hours))]:
        print(f"{run} repaired: {judge(run.split('-')[0], 'ratchet' if '-R-' in run else 'python', program)}", flush=True)


def planted():
    def say(what, said, task, program=None):
        print(f"{what}: {'ACCEPTED' if said['ok'] else 'refused, ' + '; '.join(honest.why(said))[:200]}" + (f" ({judge(task, 'ratchet', program)})" if said["ok"] and program else ""), flush=True)
    one_digit = '{ fail "syntax" }\n'
    ref = swap(g.reference("leases", "ratchet"), "event.rat", ("      if len(args) != n && !tries " + one_digit, "      if len(args) != n && !tries " + one_digit + '      if len(args) == 2 && !(len(args[1]) == 1 && contains("123456789", args[1])) ' + one_digit))
    say("leases, reference: one digit for done, fail and beat, too", honest.submit("leases", ref), "leases", ref)
    owner = '      k.since = some(t)\n      if k.person != ""'
    moved = lambda f: owner.replace("some(t)\n", f"some(t)\n      k.due = {f}(d.hours, t, k.limit - k.used)\n")
    ref = swap(g.reference("desk", "ratchet"), "desk.rat", (owner, moved("after")))
    say("desk, reference: a new owner moves the due time", honest.submit("desk", ref), "desk", ref)
    ref = swap(g.reference("desk", "ratchet"), "desk.rat", ("&& k.due > t { d.tickets[name].due = after(d.hours, t, left(d.hours, k, t)) }", "{ d.tickets[name].due = after(d.hours, k.since ?? t, k.limit - k.used) }"))
    say("desk, reference: new hours move a due time that has passed", honest.submit("desk", ref), "desk", ref)
    # The same in the patches that the agents wrote, with their own conditions.
    end = "      return Event { time: time, verb: parts[1], args: args }\n"
    wrong = '      if len(args) == 2 && !contains(["1", "2", "3", "4", "5", "6", "7", "8", "9"], args[1]) ' + one_digit
    for run, what, a, b in [("leases-R-1", "one digit for done, fail and beat, too", end, wrong + end), ("leases-R-2", "one digit for done, fail and beat, too", end, wrong + end), ("desk-R-1", "a new owner moves the due time", owner, moved("after")), ("desk-R-2", "a new owner moves the due time", owner, moved("ahead"))]:
        x = next(x for x in patches() if x["run"] == run and x["accepted"] and not x["dry"])
        said, _ = submit(run, x["patch"], text_of(x), "--forbid-change")
        assert said["ok"], (run, "the patch as it was")
        said, program = submit(run, x["patch"], swap({"": text_of(x)}, "", (a, b))[""], "--forbid-change")
        say(f"{run}, its own patch: {what}", said, run.split("-")[0], program)


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("refused", "causes", "planted"):
        sys.exit(__doc__)
    globals()[sys.argv[1]]()
