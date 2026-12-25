"""The hidden tests of the second benchmark. Agents never see this file: jail.sh hides the repository.

A case has a name, a label (neutral, python or ratchet: whose usual habits it is a trap for), the
sentence of the task that it checks, and steps in one folder: files are written, the program is
run, files are compared. Expected results are written by hand, built together with the input, or
come from the program as it was or from a slow model below. None comes from a reference solution.
"""
import bisect, copy, itertools, os, random, re, subprocess, sys, tempfile
from collections import namedtuple

HERE = os.path.dirname(os.path.abspath(__file__))
Case = namedtuple("Case", "name label cites steps")
TODAY = "Everything else stays as it is today."


def run(stdin, want):
    return "run", stdin, want


def talk(*pairs):
    """Commands with their answers. An answer of None: the command prints nothing."""
    return run("".join(q + "\n" for q, _ in pairs), "".join(a + "\n" for _, a in pairs if a is not None))


def write(**files):
    return "write", {k.replace("__", "/").replace("_", "."): v for k, v in files.items()}


def files(**want):
    return "files", {k.replace("__", "/").replace("_", "."): v for k, v in want.items()}


def old(task, stdin):
    """What the program answers today."""
    with tempfile.TemporaryDirectory() as w:
        return subprocess.run([sys.executable, "-B", f"{HERE}/tasks/{task}/python/main.py"], input=stdin, cwd=w, capture_output=True, check=True, encoding="utf-8").stdout


class No(Exception):
    pass


class Skip(Exception):
    """The task doesn't say which of two answers is right, so it isn't asked."""


# --- holds ----------------------------------------------------------------------------------

class Ledger:
    """Nothing is ever removed or summed up in advance: every question looks at everything that happened."""

    def __init__(self):
        self.accounts, self.holds, self.now = [], [], 0

    def copy(self):
        o = Ledger()
        o.accounts, o.holds, o.now = [a[:] for a in self.accounts], [h[:] for h in self.holds], self.now
        return o

    def find(self, name):
        for a in self.accounts:
            if a[0] == name:
                return a

    def live(self, name=None):
        return [h for h in self.holds if not h[4] and h[3] > self.now and name in (None, h[1])]

    def free(self, name):
        return self.find(name)[1] - sum(h[2] for h in self.live(name))

    def do(self, line):
        v, *a = line.split(" ")
        wrong = []
        def number(s, low):
            if not s.isascii() or not s.isdigit() or len(s) > 12 or int(s) < low:
                wrong.append("syntax")
                return low
            return int(s)
        words = {"open": 1, "close": 1, "deposit": 2, "limit": 2, "transfer": 3, "time": 1, "hold": 3, "capture": 1, "release": 1}
        if v not in words:
            raise No("unknown")
        if len(a) != words[v] or "" in a:
            raise No("syntax")
        if v == "open":
            if self.find(a[0]):
                raise No("exists")
            self.accounts.append([a[0], 0, None])
        elif v == "time":
            t = number(a[0], 0)
            if wrong:
                raise No("syntax")
            if t < self.now:
                raise No("time")
            self.now = t
        elif v in ("capture", "release"):
            i = number(a[0], 1)
            if wrong:
                raise No("syntax")
            found = [h for h in self.live() if h[0] == i]
            if not found:
                raise No("hold")
            found[0][4] = True
            if v == "capture":
                self.find(found[0][1])[1] -= found[0][2]
        elif v == "hold":
            n, until = number(a[1], 1), number(a[2], 0)
            if not self.find(a[0]):
                wrong.append("account")
            if len(set(wrong)) > 1:
                raise Skip()
            if wrong:
                if wrong[0] == "account" and until <= self.now:
                    raise Skip()
                raise No(wrong[0])
            if until <= self.now:
                raise No("time")
            if n > self.free(a[0]):
                raise No("funds")
            self.holds.append([len(self.holds) + 1, a[0], n, until, False])
            return f"hold {len(self.holds)}"
        else:
            n = number(a[-1], 1) if v != "close" else 0
            if wrong:
                raise No("syntax")
            names = [a[1], a[0]] if v == "transfer" else [a[0]]
            if not all(self.find(x) for x in names):
                raise No("account")
            x = self.find(a[0])
            if v == "close":
                if self.live(a[0]):
                    raise No("holds")
                if x[1]:
                    raise No("funds")
                self.accounts.remove(x)
            elif v == "limit":
                if x[1] > n:
                    raise No("limit")
                x[2] = n
            else:
                y = self.find(a[1]) if v == "transfer" else x
                if v == "transfer" and self.free(a[0]) < n:
                    raise No("funds")
                if y[2] is not None and x is not y and y[1] + n > y[2] or v == "deposit" and y[2] is not None and y[1] + n > y[2]:
                    raise No("limit")
                if v == "transfer":
                    x[1] -= n
                y[1] += n
        return "ok"

    def table(self):
        wide = max([len(a[0]) for a in self.accounts], default=0)
        return [a[0] + " " * (wide - len(a[0])) + f" {a[1]} {self.free(a[0])}" for a in self.accounts]


def random_holds(seed):
    r, m, pairs = random.Random(seed), Ledger(), []
    names = ["a", "bo", "carl", "dora-long"]
    def one():
        n = lambda: str(r.choice([1, 2, 5, 10, 30, r.randrange(1, 60)]))
        v = r.choice(["open", "deposit", "deposit", "deposit", "limit", "transfer", "transfer", "close", "time", "time", "hold", "hold", "hold", "hold", "capture", "release"])
        a = r.choice(names)
        return {"open": f"open {a}", "close": f"close {a}", "deposit": f"deposit {a} {n()}", "limit": f"limit {a} {r.randrange(20, 200)}", "transfer": f"transfer {a} {r.choice(names)} {n()}",
                "time": f"time {max(0, m.now + r.choice([0, 1, 2, 5, 10, -1]))}", "hold": f"hold {a} {n()} {m.now + r.choice([0, 1, 2, 5, 10, 20])}"}.get(v) or f"{v} {r.randrange(1, len(m.holds) + 3)}"
    def attempt(ledger, line):
        try:
            return ledger.do(line), True
        except No as e:
            return f"error: {e}", False
    while len(pairs) < 120:
        try:
            if r.random() < .15:
                trial, lines, bad = m.copy(), [], None
                for k in range(1, r.randrange(2, 7)):
                    line = one()
                    before = trial.copy()
                    a, ok = attempt(trial, line)
                    if not ok and r.random() < .6:        # most batches should succeed
                        trial = before
                        continue
                    lines.append(line)
                    if not ok:
                        bad = f"error: line {len(lines)}: {a[7:]}"
                        break
                pairs += [("batch", None)] + [(l, None) for l in lines] + [("end", bad or f"ok {len(lines)}")]
                m = m if bad else trial
            else:
                line = one()
                pairs.append((line, attempt(m.copy(), line)[0]))
                trial = m.copy()
                if attempt(trial, line)[1]:
                    m = trial
        except Skip:
            continue
        if r.random() < .3:
            pairs.append(("table", "\n".join(m.table()) if m.accounts else None))
    return talk(*pairs)


def holds():
    ok = "ok"
    start = [("open ann", ok), ("open bo", ok), ("deposit ann 100", ok), ("deposit bo 10", ok)]
    live = "A hold is live from then on until it is captured, released, or the clock reaches UNTIL."
    trace = "A batch that fails leaves no trace: everything is as if the batch had never been there."
    table = "the name, filled up with spaces to as many characters as the longest name has; a space; the balance; a space; the free money."
    return [
        Case("holds and the table", "neutral", "The free money of an account is its balance minus its live holds.", [talk(*start, ("hold ann 30 5", "hold 1"), ("hold ann 20 9", "hold 2"), ("table", "ann 100 50\nbo  10 10"), ("capture 1", ok), ("table", "ann 70 50\nbo  10 10"), ("release 2", ok), ("table", "ann 70 70\nbo  10 10"), ("show", "ann 70\nbo 10"))]),
        Case("a hold ends when the clock reaches its time", "neutral", live, [talk(*start, ("hold ann 60 10", "hold 1"), ("hold ann 40 11", "hold 2"), ("time 9", ok), ("transfer ann bo 1", "error: funds"), ("time 10", ok), ("table", "ann 100 60\nbo  10 10"), ("capture 1", "error: hold"), ("release 1", "error: hold"), ("transfer ann bo 60", ok), ("transfer ann bo 1", "error: funds"), ("capture 2", ok), ("table", "ann 0 0\nbo  70 70"))]),
        Case("the clock", "neutral", "The clock starts at 0 and never goes back: a T below the current time answers `error: time`.", [talk(("time 0", ok), ("time 5", ok), ("time 5", ok), ("time 4", "error: time"), ("time 0", "error: time"), *start, ("hold ann 1 5", "error: time"), ("hold ann 1 4", "error: time"), ("hold ann 1 0", "error: time"), ("hold ann 1 6", "hold 1"))]),
        Case("time before funds", "neutral", "If UNTIL is not later than the clock, the answer is `error: time`; otherwise, if N is more than the free money of the account, it is `error: funds`.", [talk(*start, ("time 7", ok), ("hold ann 101 7", "error: time"), ("hold ann 101 8", "error: funds"), ("hold ann 100 8", "hold 1"), ("hold ann 1 8", "error: funds"), ("hold bo 11 9", "error: funds"), ("hold bo 10 9", "hold 2"))]),
        Case("a refused hold uses up no ID", "neutral", "The first hold ever made has the ID 1, the next one 2, and so on.", [talk(*start, ("hold ann 101 8", "error: funds"), ("hold cy 1 8", "error: account"), ("hold ann 1 8", "hold 1"), ("release 1", ok), ("hold ann 1 8", "hold 2"), ("time 8", ok), ("hold ann 1 9", "hold 3"))]),
        Case("transfers take free money only", "neutral", "`transfer` can only take free money, too; otherwise it answers `error: funds`.", [talk(*start, ("hold ann 70 5", "hold 1"), ("transfer ann bo 31", "error: funds"), ("transfer ann ann 31", "error: funds"), ("transfer ann bo 30", ok), ("transfer ann bo 1", "error: funds"), ("transfer bo ann 40", ok), ("table", "ann 110 40\nbo  0 0"))]),
        Case("a hold ends once", "neutral", "Both answer `ok`, or `error: hold` if there is no live hold with this ID.", [talk(*start, ("capture 1", "error: hold"), ("hold ann 5 5", "hold 1"), ("hold ann 6 5", "hold 2"), ("capture 1", ok), ("capture 1", "error: hold"), ("release 1", "error: hold"), ("release 2", ok), ("capture 2", "error: hold"), ("capture 3", "error: hold"), ("table", "ann 95 95\nbo  10 10"))]),
        Case("closing", "neutral", "An account with live holds can't be closed. The answer is then `error: holds`, not `error: funds`.", [talk(*start, ("hold ann 100 5", "hold 1"), ("close ann", "error: holds"), ("close bo", "error: funds"), ("capture 1", ok), ("close ann", ok), ("open ann", ok), ("deposit ann 9", ok), ("capture 1", "error: hold"), ("hold bo 10 5", "hold 2"), ("time 5", ok), ("close bo", "error: funds"), ("table", "bo  10 10\nann 9 9"))]),
        Case("numbers", "neutral", "N and ID are numbers like the amounts of today. So are T and UNTIL, except that they can be 0.", [talk(*start, *[(q, "error: syntax") for q in ["time", "time x", "time -1", "time 1234567890123", "time 1 2", "hold ann 5", "hold ann 0 5", "hold ann x 5", "hold ann 5 x", "hold ann 5 5 5", "capture", "capture 0", "capture x", "release 0", "release 1 2"]], ("time 123456789012", ok))]),
        Case("limits don't look at holds", "neutral", TODAY, [talk(*start, ("hold ann 90 5", "hold 1"), ("limit ann 99", "error: limit"), ("limit ann 105", ok), ("deposit ann 6", "error: limit"), ("deposit ann 5", ok), ("transfer bo ann 1", "error: limit"), ("capture 1", ok), ("transfer bo ann 1", ok), ("table", "ann 16 16\nbo  9 9"))]),
        Case("new commands in a batch", "neutral", "All the new commands can be used in a batch, except `table`, which is unknown there like `show`.", [talk(*start, ("batch", None), ("time 3", None), ("hold ann 50 5", None), ("hold ann 50 9", None), ("time 5", None), ("transfer ann bo 50", None), ("capture 2", None), ("end", "ok 6"), ("table", "ann 0 0\nbo  60 60"), ("time 4", "error: time"), ("batch", None), ("time 6", None), ("table", None), ("end", "error: line 2: unknown"), ("batch", None), ("show", None), ("end", "error: line 1: unknown"), ("hold bo 1 6", "hold 3"))]),
        Case("a failed batch gives back its IDs and its time", "neutral", trace, [talk(*start, ("hold ann 1 50", "hold 1"), ("batch", None), ("time 20", None), ("hold ann 5 30", None), ("hold ann 6 30", None), ("transfer ann bo 1000", None), ("end", "error: line 4: funds"), ("hold ann 7 1", "hold 2"), ("time 1", ok), ("table", "ann 100 99\nbo  10 10"))]),
        Case("a failed batch gives back the holds it ended", "python", trace, [talk(*start, ("hold ann 10 5", "hold 1"), ("hold ann 20 50", "hold 2"), ("hold ann 30 50", "hold 3"), ("batch", None), ("capture 2", None), ("release 3", None), ("time 5", None), ("close cy", None), ("end", "error: line 4: account"), ("table", "ann 100 40\nbo  10 10"), ("capture 1", ok), ("capture 2", ok), ("release 3", ok), ("table", "ann 70 70\nbo  10 10"))]),
        Case("table: a name with an accent", "ratchet", table, [talk(("open zoé", ok), ("open anna", ok), ("deposit zoé 5", ok), ("table", "zoé  5 5\nanna 0 0"))]),
        Case("table: the longest name isn't ASCII", "ratchet", table, [talk(("open 日本語の人", ok), ("open é", ok), ("open anna", ok), ("deposit anna 5", ok), ("table", "日本語の人 0 0\né     0 0\nanna  5 5"))]),
        Case("table: no accounts", "neutral", table, [talk(("table", None), ("open a", ok), ("table", "a 0 0"), ("close a", ok), ("table", None))]),
        Case("what there was before", "neutral", TODAY, [run(q := "open a\nopen a\npay\nopen b c\nlimit a 9\ndeposit a 10\ndeposit a 9\nlimit a 8\nlimit a 9\nopen b\ntransfer a b 10\ntransfer a b 4\nshow\nbatch\nopen c\ndeposit c x\nend\nbatch\nend\nshow\nclose a\ntransfer b a 4\nbatch\nopen q\n", old("holds", q))]),
        *[Case(f"random {s}", "neutral", "The free money of an account is its balance minus its live holds.", [random_holds(s)]) for s in range(8)],
    ]


# --- leases ---------------------------------------------------------------------------------

class Jobs:
    """Goes through time second by second."""

    def __init__(self):
        self.now, self.jobs, self.leases, self.places = 0, {}, [], 0

    def back(self, job):
        self.places += 1
        self.jobs[job].update(state="waiting", place=self.places)

    def lost(self, lease):
        lease["live"] = False
        j = self.jobs[lease["job"]]
        if j["tries"] and j["used"] == j["tries"]:
            j["state"] = "dead"
        else:
            self.back(lease["job"])

    def do(self, t, v, *a):
        while self.now < t:
            self.now += 1
            for l in self.leases:
                if l["live"] and l["until"] == self.now:
                    self.lost(l)
        if v == "add":
            if a[0] in self.jobs:
                raise No("exists")
            self.jobs[a[0]] = {"tries": int(a[1]) if len(a) > 1 else 0, "used": 0}
            self.back(a[0])
        elif v == "revive":
            if a[0] not in self.jobs or self.jobs[a[0]]["state"] != "dead":
                raise No("job")
            self.jobs[a[0]]["used"] = 0
            self.back(a[0])
        elif v == "take":
            waiting = [(j["place"], n) for n, j in self.jobs.items() if j["state"] == "waiting"]
            if not waiting:
                return "none"
            job = min(waiting)[1]
            self.jobs[job]["state"] = "leased"
            self.jobs[job]["used"] += 1
            self.leases.append({"worker": a[0], "job": job, "until": self.now + 30, "live": True})
            return f"lease {len(self.leases)} {job}"
        elif v == "list":
            out = []
            for n, j in self.jobs.items():
                who = [" " + l["worker"] for l in self.leases if l["live"] and l["job"] == n]
                out.append(n[:12] + " " + j["state"] + "".join(who))
            return "\n".join(out) or None
        else:
            i = int(a[1])
            if not 1 <= i <= len(self.leases) or not self.leases[i - 1]["live"] or self.leases[i - 1]["worker"] != a[0]:
                raise No("lease")
            l = self.leases[i - 1]
            if v == "done":
                l["live"], self.jobs[l["job"]]["state"] = False, "done"
            elif v == "fail":
                self.lost(l)
            else:
                l["until"] = self.now + 30
        return "ok"


def random_leases(seed):
    r, m, pairs, t = random.Random(seed), Jobs(), [], 0
    for _ in range(150):
        t += r.choice([0, 0, 1, 1, 3, 7, 15, 30])
        n = len(m.leases)
        v = r.choice(["add", "take", "take", "take", "done", "fail", "beat", "beat", "list", "revive"])
        job, worker = f"job{r.randrange(9)}", r.choice(["ann", "bo", "cy"])
        i = r.choice([n, n, n - 1, n - 2, r.randrange(n + 2)])
        if 1 <= i <= n and r.random() < .8:
            worker = m.leases[i - 1]["worker"]
        a = {"add": [job] + ([str(r.randrange(1, 4))] if r.random() < .7 else []), "take": [worker], "list": [], "revive": [job]}.get(v, [worker, str(max(i, 0))])
        said = max(0, t - r.choice([0, 0, 0, 5, 40]))
        try:
            answer = m.do(max(m.now, said), v, *a)
        except No as e:
            answer = f"error: {e}"
        pairs.append((" ".join([str(said), v, *a]), answer))
        t = m.now
    return talk(*pairs)


def leases():
    ok, late = "ok", "error: lease"
    bug = "`done`, `fail` and `beat` may only count while the lease they name is live and belongs to this worker."
    back = "When the time of a lease is over, its job goes back to the end of the queue at that moment, before anything else happens at that time or later."
    tries = "When the last of these leases ends without `done`, the job is dead: no worker gets it any more, and `list` shows `JOB dead`."
    digit = "TRIES is a single digit from 1 to 9; anything else is `error: syntax`."
    return [
        Case("too late", "neutral", bug, [talk(("0 add wash", ok), ("0 take ann", "lease 1 wash"), ("31 done ann 1", late), ("31 list", "wash waiting"), ("32 fail ann 1", late), ("33 beat ann 1", late), ("34 list", "wash waiting"), ("35 take bo", "lease 2 wash"), ("35 take cy", "none"), ("36 done ann 1", late), ("36 fail ann 1", late), ("37 list", "wash leased bo"), ("40 done bo 2", ok), ("41 list", "wash done"))]),
        Case("exactly at its end", "neutral", "A lease that lasts until T has ended when the clock shows T.", [talk(("5 add a", ok), ("5 add b", ok), ("5 take ann", "lease 1 a"), ("6 take ann", "lease 2 b"), ("34 beat ann 1", ok), ("36 beat ann 2", late), ("63 list", "a leased ann\nb waiting"), ("64 done ann 1", late), ("64 list", "a waiting\nb waiting"))]),
        Case("a second before its end", "neutral", bug, [talk(("5 add a", ok), ("5 take ann", "lease 1 a"), ("34 done ann 1", ok), ("99 list", "a done"))]),
        Case("the same worker has the job again", "neutral", bug, [talk(("0 add a", ok), ("0 take ann", "lease 1 a"), ("40 take ann", "lease 2 a"), ("41 done ann 1", late), ("42 beat ann 1", late), ("43 fail ann 1", late), ("44 list", "a leased ann"), ("69 done ann 2", ok), ("69 list", "a done"))]),
        Case("answered already", "neutral", "A lease is no longer live when its time is over, or after `done` or `fail`.", [talk(("0 add a", ok), ("0 take ann", "lease 1 a"), ("1 fail ann 1", ok), ("1 fail ann 1", late), ("1 done ann 1", late), ("1 beat ann 1", late), ("1 list", "a waiting"), ("2 take bo", "lease 2 a"), ("2 take bo", "none"), ("3 done bo 2", ok), ("3 done bo 2", late), ("3 fail bo 2", late), ("3 take cy", "none"), ("3 list", "a done"))]),
        Case("another worker's lease", "neutral", bug, [talk(("0 add a", ok), ("0 take ann", "lease 1 a"), ("1 done bo 1", late), ("1 fail bo 1", late), ("20 beat bo 1", late), ("30 list", "a waiting"), ("30 done ann 7", late))]),
        Case("events that arrive late", "neutral", "Events can arrive late, so the clock always shows the highest time in the log so far.", [talk(("0 add a", ok), ("0 take ann", "lease 1 a"), ("50 add b", ok), ("10 done ann 1", late), ("20 list", "a waiting\nb waiting"), ("5 take bo", "lease 2 a"), ("79 beat bo 2", ok), ("6 done bo 2", ok), ("6 list", "a done\nb waiting"))]),
        Case("back in the queue at that moment", "neutral", back, [talk(("0 add a", ok), ("0 take ann", "lease 1 a"), ("30 add b", ok), ("31 add c", ok), ("40 take ann", "lease 2 a"), ("40 take ann", "lease 3 b"), ("40 take ann", "lease 4 c"))]),
        Case("the one that ended first goes first", "neutral", "If this happens to several leases between two events, the one that ended first goes first.", [talk(("0 add a", ok), ("0 add b", ok), ("0 add c", ok), ("0 take ann", "lease 1 a"), ("5 take ann", "lease 2 b"), ("10 take ann", "lease 3 c"), ("20 beat ann 1", ok), ("21 beat ann 2", ok), ("99 list", "a waiting\nb waiting\nc waiting"), ("99 take bo", "lease 4 c"), ("99 take bo", "lease 5 a"), ("99 take bo", "lease 6 b"))]),
        Case("dead after the last lease", "neutral", tries, [talk(("0 add a 2", ok), ("0 add b 1", ok), ("0 take ann", "lease 1 a"), ("0 take ann", "lease 2 b"), ("1 fail ann 1", ok), ("1 take ann", "lease 3 a"), ("1 list", "a leased ann\nb leased ann"), ("30 list", "a leased ann\nb dead"), ("31 list", "a dead\nb dead"), ("32 take ann", "none"), ("32 done ann 3", late), ("32 add a", "error: exists"), ("32 add a 3", "error: exists"))]),
        Case("done with the last lease", "neutral", tries, [talk(("0 add a 1", ok), ("0 take ann", "lease 1 a"), ("29 beat ann 1", ok), ("58 done ann 1", ok), ("99 list", "a done"), ("99 revive a", "error: job"))]),
        Case("no limit", "neutral", "Without TRIES there is no limit, as today.", [talk(("0 add a", ok), *[p for i in range(1, 25) for p in ((f"{i} take ann", f"lease {i} a"), (f"{i} fail ann {i}", ok))], ("25 list", "a waiting"))]),
        Case("revive", "neutral", "`T revive JOB` puts a dead job at the end of the queue, with all of its tries again, and answers `ok`.", [talk(("0 add a 2", ok), ("0 add b", ok), *[(f"1 {q}", a) for q, a in [("take ann", "lease 1 a"), ("fail ann 1", ok), ("take ann", "lease 2 b"), ("take ann", "lease 3 a"), ("fail ann 2", ok), ("fail ann 3", ok), ("list", "a dead\nb waiting"), ("revive a", ok), ("list", "a waiting\nb waiting"), ("take ann", "lease 4 b"), ("take ann", "lease 5 a"), ("fail ann 5", ok), ("take ann", "lease 6 a"), ("list", "a leased ann\nb leased ann"), ("fail ann 6", ok), ("list", "a dead\nb leased ann"), ("revive a", ok), ("take bo", "lease 7 a"), ("done bo 7", ok)]])]),
        Case("what can't be revived", "neutral", "If the job isn't dead or doesn't exist, the answer is `error: job`.", [talk(("0 add a 1", ok), ("0 revive a", "error: job"), ("0 revive b", "error: job"), ("0 take ann", "lease 1 a"), ("29 revive a", "error: job"), ("30 revive a", ok), ("30 revive a", "error: job"), ("30 take ann", "lease 2 a"), ("31 done ann 2", ok), ("32 revive a", "error: job"), ("32 revive", "error: syntax"), ("32 revive a b", "error: syntax"))]),
        Case("wrong numbers of tries", "neutral", digit, [talk(*[(f"0 add a {x}", "error: syntax") for x in ["0", "10", "01", "x", "-1", "+1", "1.0", "1 1"]], ("0 add a 9", ok), ("0 list", "a waiting"))]),
        Case("digits of other scripts", "python", digit, [talk(*[(f"0 add a {x}", "error: syntax") for x in ["٣", "²", "３", "1_"]], ("0 list", None), ("0 add a 3", ok))]),
        Case("the first 12 characters", "neutral", "`list` shows only the first 12 characters of the name of a job.", [talk(("0 add abcdefghijkl", ok), ("0 add abcdefghijklm", ok), ("0 add abc", ok), ("0 take ann", "lease 1 abcdefghijkl"), ("0 take ann-with-a-long-name", "lease 2 abcdefghijklm"), ("0 list", "abcdefghijkl leased ann\nabcdefghijkl leased ann-with-a-long-name\nabc waiting"))]),
        Case("the first 12 characters, not bytes", "ratchet", "`list` shows only the first 12 characters of the name of a job.", [talk(("0 add éééééééééééé", ok), ("0 add straßenbahnfahrt", ok), ("0 add 日本語日本語日本語日本語日", ok), ("0 list", "éééééééééééé waiting\nstraßenbahnf waiting\n日本語日本語日本語日本語 waiting"))]),
        Case("what there was before", "neutral", TODAY, [run(q := "0 add a\n0 add a\n1 stop a\n1 add\nx add b\n1\n\n2 take ann\n3 done bob 1\n3 done ann x\n4 add b\n4 list\n5 take ann\n5 take ann\n6 done ann 1\n6 fail ann 2\n6 take bob\n7 list\n", old("leases", q))]),
        Case("times have up to 9 digits", "neutral", TODAY, [talk(("1234567890 add a", "error: syntax"), (" add a", "error: syntax"), ("123456789 add a", ok), ("123456789 list", "a waiting"))]),
        *[Case(f"random {s}", "neutral", bug, [random_leases(s)]) for s in range(10)],
    ]


# --- desk -----------------------------------------------------------------------------------

HOUR, DAY = 3600, 86400


def stamp(t):
    return f"{t // DAY} {t % DAY // HOUR:02}:{t % HOUR // 60:02}:{t % 60:02}"


class Helpdesk:
    """Asks about every minute (or second) by itself whether somebody works in it, and keeps all that ever happened."""

    def __init__(self, days, unit=60):
        self.days, self.unit = days, unit
        self.set, self.closed, self.tickets, self.known = [], set(), [], {}
        self.count()

    def shifts(self, day):
        """The shifts that begin on a day, in minutes since its midnight."""
        out = [(540, 1020)] if day % 7 < 5 else []
        for first, weekday, new in self.set:
            if first <= day and weekday == day % 7:
                out = new
        return [] if day < 0 or day in self.closed else out

    def count(self):
        """How much working time there is before each minute."""
        self.sum = [0]
        for day in range(self.days):
            today, before = tuple(self.shifts(day)), tuple(self.shifts(day - 1))
            if (today, before) not in self.known:
                works = lambda m: any(a <= m < b for a, b in today) or any(a <= m + 1440 < b for a, b in before)
                self.known[today, before] = list(itertools.accumulate(works(u * self.unit // 60) * self.unit for u in range(DAY // self.unit)))
            last = self.sum[-1]
            self.sum += [last + n for n in self.known[today, before]]

    def between(self, a, b):
        return self.sum[b // self.unit] - self.sum[a // self.unit]

    def after(self, t, n):
        if n <= 0:
            return t
        u = bisect.bisect_left(self.sum, self.sum[t // self.unit] + n)
        if u >= len(self.sum):
            raise Skip()        # later than the model can see
        return u * self.unit

    def open(self):
        return [k for k in self.tickets if not k["done"]]

    def used(self, k, t):
        """Over the times in which its clock ran: [from, to, person]."""
        return sum(self.between(a, min(t, b if b is not None else t)) for a, b, _ in k["runs"] if a < t)

    def left(self, k, t):
        return k["limit"] - self.used(k, t)

    def runs(self, k):
        return bool(k["runs"]) and k["runs"][-1][1] is None

    def due(self, k):
        """Counted from the last time at which it was opened, came back or got more time."""
        return self.after(k["mark"], self.left(k, k["mark"]))

    def late(self, n):
        return f"{n} left" if n >= 0 else f"late by {-n}"

    def ordered(self):
        return sorted((k for k in self.open() if self.runs(k)), key=self.due)

    def do(self, t, v, *a):
        if v == "hours":
            new = []
            for s in a[1:]:
                x, y = ((int(e[:2]) * 60 + int(e[3:])) for e in s.split("-"))
                new.append((x, y if y > x else y + 1440))
            last = {d: bool(d < 5) for d in range(7)}
            for _, d, s in self.set + [(0, WEEK.index(a[0]), new)]:
                last[d] = bool(s)
            if not any(last.values()):
                raise No("hours")
            self.set.append((t // DAY + 1, WEEK.index(a[0]), new))
            self.count()
            return "ok"
        if v == "closed":
            if int(a[0]) <= t // DAY:
                raise No("day")
            self.closed.add(int(a[0]))
            self.count()
            return "ok"
        if v == "list":
            wait = sorted((k for k in self.open() if not self.runs(k)), key=lambda k: self.left(k, t))
            return "\n".join([f"{k['name']} due {stamp(self.due(k))}" for k in self.ordered()] + [f"{k['name']} waits, {self.late(self.left(k, t))}" for k in wait]) or None
        if v == "next":
            return next((k["name"] for k in self.ordered() if k["runs"][-1][2] == a[0]), "none")
        if v == "work":
            return str(sum(self.between(x, t if y is None else y) for k in self.tickets for x, y, who in k["runs"] if who == a[0]))
        if v == "sum":
            done = [k for k in self.tickets if k["done"]]
            return f"{len(done)} done, {sum(self.left(k, k['done'][0]) < 0 for k in done)} late, {len(self.open())} open"
        k = next((k for k in self.open() if k["name"] == a[0]), None)
        if v == "open":
            if k:
                raise No("exists")
            k = {"name": a[0], "limit": int(a[1]), "runs": [[t, None, ""]], "mark": t, "done": None, "person": ""}
            self.tickets.append(k)
            return f"due {stamp(self.due(k))}"
        if not k:
            raise No("ticket")
        if v == "left":
            return self.late(self.left(k, t))
        if v == "back":
            if self.runs(k):
                raise No("not waiting")
            k["runs"].append([t, None, k["person"]])
            k["mark"] = t
            return f"due {stamp(self.due(k))}"
        if v == "wait" and not self.runs(k):
            raise No("waiting")
        if v == "more":
            k["limit"] += int(a[1])
            if not self.runs(k):
                return self.late(self.left(k, t))
            k["mark"] = t
            return f"due {stamp(self.due(k))}"
        if v == "give":
            k["person"] = a[1]
        if self.runs(k):
            k["runs"][-1][1] = t
            if v == "give":
                k["runs"].append([t, None, a[1]])
        if v == "done":
            k["done"] = [t]
            return self.late(self.left(k, t))
        return "ok"


WEEK = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def random_desk(seed, unit=60):
    r = random.Random(seed)
    m = Helpdesk(120 if unit == 60 else 9, unit)
    t, pairs, step = r.randrange(0, 40) * 1800, [], [0, 0, 0, 600, 1800, 3600, 3600, 7200, 5 * HOUR, 9 * HOUR, 16 * HOUR] if unit == 60 else [0, 1, 1, 7, 60, 1799, 1800, 3600, 3 * HOUR]
    clock = lambda: f"{r.choice([0, 5, 6, 8, 9, 12, 13, 17, 20, 22, 23]):02}:{r.choice(['00', '00', '00', '30']) if r.random() < .8 else f'{r.randrange(60):02}'}"
    def one():
        v = r.choice(["open"] * 5 + ["give"] * 3 + ["wait"] * 2 + ["back"] * 3 + ["more", "left", "left", "done", "done", "list", "list", "next", "next", "work", "work", "sum"] + ["hours"] * (2 if len(m.set) < 14 else 0) + ["closed"] * (len(m.closed) < 9))
        there = [k["name"] for k in m.open()]
        name, who = r.choice([x for x in "abcdefg" if (x in there) != (v == "open")] or ["a"]) if r.random() < .85 else r.choice("abcdefg"), r.choice(["ann", "bo"])
        n = str(r.choice([1, 2, 10, 60, 120, 480, 481, 960, 2400, r.randrange(1, 3000)]) * 60 if unit == 60 else r.choice([1, 59, 60, 1800, 3600, 28800, r.randrange(1, 40000)]))
        shifts = [clock() + "-" + r.choice([clock(), clock(), "24:00"]) for _ in range(r.choice([0, 1, 1, 1, 2, 3]))]
        return [v] + {"open": [name, n], "more": [name, n], "give": [name, who], "next": [who], "work": [who], "list": [], "sum": [], "hours": [r.choice(WEEK), *shifts], "closed": [str(t // DAY + r.choice([0, 1, 1, 1, 2, 3, 8]))]}.get(v, [name])
    while len(pairs) < (110 if unit == 60 else 50):
        t = t + r.choice(step)
        if t >= (m.days - (45 if unit == 60 else 3)) * DAY:
            break
        e, keep = one(), (*copy.deepcopy((m.set, m.closed, m.tickets)), m.sum)
        try:
            answer = m.do(t, *e)
            m.do(t, "list")         # is everything still where the model can see it?
        except No as x:
            answer = f"error: {x}"
        except Skip:
            m.set, m.closed, m.tickets, m.sum = keep
            continue
        pairs.append((" ".join([stamp(t), *e]), answer))
    return talk(*pairs)


def long_log(seed, always=False):
    """5,000 events in 30 years. With the usual hours, the working day number w is day w // 5 * 7 + w % 5; after a change to
    `always`, all time is working time. So the input is built from the answers."""
    r, pairs, x, k = random.Random(seed), [], 0, 0
    if always:
        for d in WEEK:
            pairs.append((f"0 00:00:00 hours {d} {r.choice(['00:00-24:00', '00:00-00:00', '00:00-13:00 13:00-24:00', '12:00-12:00 00:00-24:00'])}", "ok"))
        x = DAY
    def when(x, end):
        """The moment at which x seconds of working time are over; `end`: at closing time, not when the next day begins."""
        if always:
            return x
        w, s = divmod(x, 8 * HOUR)
        if end and s == 0:
            w, s = w - 1, 8 * HOUR
        return (w // 5 * 7 + w % 5) * DAY + 9 * HOUR + s
    whole = 30 * 365 * DAY if always else 30 * 260 * 8 * HOUR
    limit = lambda: r.choice([r.randrange(1, 5000000), 8 * HOUR * r.randrange(1, 170), 9999999])
    while len(pairs) < 5000:
        n, gone = limit(), r.choice([r.randrange(1, 5000000), 8 * HOUR * r.randrange(1, 170)])
        x += r.randrange(whole // 2500)
        pairs.append((f"{stamp(when(x, False))} open t{k} {n}", f"due {stamp(when(x + n, True))}"))
        pairs.append((x + gone, k, n - gone))
        k += 1
    asked = sorted((p for p in pairs if len(p) == 3), key=lambda p: p[0])
    out, opened = [], [p for p in pairs if len(p) == 2]
    at = lambda p: (int(p[0].split(" ")[0]), p[0].split(" ")[1])
    for a, n, left in asked:
        s = stamp(when(a, False))
        out.append((f"{s} done t{n}", f"{left} left" if left >= 0 else f"late by {-left}"))
    return talk(*sorted(opened + out, key=at))


def desk():
    ok = "ok"
    sets = "`T hours WEEKDAY SHIFT...` sets the shifts of a weekday, `mon` to `sun`, for all days after the day of T."
    keep = "The days up to then keep the hours that they had."
    begins = "A shift belongs to the day on which it begins, also the part after midnight."
    end = "If its end is not later than its beginning, it ends on the next day."
    once = "Shifts can overlap; the time in which they do counts once."
    follow = "After a change, every answer is as if the new hours had been known from the beginning."
    holiday = "`T closed DAY` makes a day a holiday: no shift begins on it, whatever hours are set."
    none = "The answer is `ok`, or `error: hours` if no weekday would have a shift any more; then nothing changes."
    quick = "A log of 5,000 events has to be answered in 10 seconds, even if it covers 30 years and tickets have weeks or months to be answered."
    wrong = "A line that is written in a wrong way is `error: syntax`, as today."
    return [
        Case("work on a Saturday", "neutral", sets, [talk(("4 10:30:00 hours sat 08:00-12:00 13:00-15:30", ok), ("4 15:00:00 open a 14400", "due 5 10:00:00"), ("4 15:00:00 open b 21600", "due 5 12:00:00"), ("4 15:00:00 open c 21601", "due 5 13:00:01"), ("4 15:00:00 open d 30600", "due 5 15:30:00"), ("4 15:00:00 open e 30601", "due 7 09:00:01"), ("5 12:30:00 left d", "9000 left"), ("6 12:00:00 left e", "1 left"), ("6 12:00:00 done d", "0 left"), ("12 09:00:00 left e", "late by 147599"))]),
        Case("today keeps its hours", "neutral", keep, [talk(("0 08:00:00 hours mon 12:00-13:00", ok), ("0 08:00:00 open a 28800", "due 0 17:00:00"), ("0 08:00:00 open b 144000", "due 4 17:00:00"), ("0 08:00:00 open c 144001", "due 7 12:00:01"), ("0 08:00:00 open d 147601", "due 8 09:00:01"), ("7 12:30:00 left d", "1801 left"), ("7 12:30:00 hours mon 06:00-07:00", ok), ("7 12:30:00 left d", "1801 left"), ("7 14:00:00 left d", "1 left"), ("14 08:00:00 done d", "late by 118799"))]),
        Case("the time that has gone by keeps its hours", "neutral", keep, [talk(("0 09:00:00 open a 100000", "due 3 12:46:40"), ("0 09:00:00 give a ann", ok), ("1 09:00:00 open b 28800", "due 1 17:00:00"), ("2 12:00:00 hours mon 09:00-10:00", ok), ("2 12:00:00 hours tue 09:00-10:00", ok), ("2 12:00:00 hours wed 09:00-10:00", ok), ("2 12:00:00 left a", "31600 left"), ("2 12:00:00 work ann", "68400"), ("2 13:00:00 left a", "28000 left"), ("3 09:00:00 left a", "13600 left"), ("3 09:00:00 done b", "late by 28800"), ("3 12:46:40 done a", "0 left"), ("3 12:46:40 work ann", "100000"))]),
        Case("due times follow", "neutral", "Open tickets follow the new hours.", [talk(("0 09:00:00 open a 72000", "due 2 13:00:00"), ("0 09:00:00 open b 28800", "due 0 17:00:00"), ("0 09:00:00 open c 57600", "due 1 17:00:00"), ("0 09:30:00 closed 1", ok), ("0 09:30:00 list", "b due 0 17:00:00\nc due 2 17:00:00\na due 3 13:00:00"), ("0 09:40:00 hours wed 09:00-19:00", ok), ("0 09:40:00 list", "b due 0 17:00:00\nc due 2 17:00:00\na due 3 11:00:00"), ("2 10:00:00 hours thu 06:00-08:00 10:00-11:00", ok), ("2 10:00:00 list", "b due 0 17:00:00\nc due 2 17:00:00\na due 3 08:00:00"), ("3 08:00:00 done a", "0 left"))]),
        Case("the order of the list follows", "neutral", follow, [talk(("0 16:00:00 open a 3600", "due 0 17:00:00"), ("0 16:00:00 open b 7200", "due 1 10:00:00"), ("0 16:00:00 wait a", ok), ("0 16:30:00 back a", "due 1 09:30:00"), ("0 16:30:00 give a ann", ok), ("0 16:30:00 give b ann", ok), ("0 16:40:00 open c 1200", "due 0 17:00:00"), ("0 16:40:00 open d 4800", "due 1 10:00:00"), ("0 16:40:00 next ann", "a"), ("0 16:40:00 list", "c due 0 17:00:00\na due 1 09:30:00\nb due 1 10:00:00\nd due 1 10:00:00"), ("0 16:50:00 hours tue 18:00-18:30", ok), ("0 16:50:00 list", "c due 0 17:00:00\na due 1 18:30:00\nb due 2 09:30:00\nd due 2 09:30:00"), ("1 18:10:00 next ann", "a"), ("1 18:10:00 done a", "1200 left"), ("1 18:10:00 next ann", "b"))]),
        Case("late tickets stay due when they were", "neutral", follow, [talk(("0 09:00:00 open a 3600", "due 0 10:00:00"), ("0 09:00:00 open b 28800", "due 0 17:00:00"), ("0 09:00:00 give a ann", ok), ("0 12:00:00 hours tue 10:00-12:00", ok), ("0 12:00:00 list", "a due 0 10:00:00\nb due 0 17:00:00"), ("0 20:00:00 hours tue 10:00-13:00", ok), ("0 20:00:00 closed 2", ok), ("0 20:00:00 list", "a due 0 10:00:00\nb due 0 17:00:00"), ("0 20:00:00 left b", "0 left"), ("0 20:00:00 left a", "late by 25200"), ("1 10:00:00 done b", "0 left"), ("1 10:00:01 done a", "late by 25201"))]),
        Case("tickets that wait", "neutral", "Open tickets follow the new hours.", [talk(("0 09:00:00 open a 36000", "due 1 11:00:00"), ("0 13:00:00 wait a", ok), ("0 13:00:00 hours tue 08:00-09:00", ok), ("0 13:00:00 list", "a waits, 21600 left"), ("0 16:00:00 back a", "due 2 13:00:00"), ("0 16:30:00 wait a", ok), ("1 08:30:00 more a 60", "19860 left"), ("1 08:30:00 back a", "due 2 14:01:00"), ("1 08:30:00 hours wed 14:00-15:00", ok), ("1 08:30:00 list", "a due 3 13:01:00"))]),
        Case("a night shift", "neutral", begins, [talk(("0 12:00:00 hours tue 22:00-06:00", ok), ("0 12:00:00 hours wed", ok), ("0 16:00:00 open a 3600", "due 0 17:00:00"), ("0 16:00:00 open b 10800", "due 2 00:00:00"), ("0 16:00:00 open c 10801", "due 2 00:00:01"), ("0 16:00:00 open d 32400", "due 2 06:00:00"), ("0 16:00:00 open e 32401", "due 3 09:00:01"), ("1 21:59:59 left d", "28800 left"), ("1 23:59:59 left d", "21601 left"), ("2 00:00:00 left d", "21600 left"), ("2 05:59:59 left d", "1 left"), ("2 12:00:00 done d", "0 left"), ("2 12:00:00 left e", "1 left"))]),
        Case("a night shift from Sunday to Monday", "neutral", begins, [talk(("0 12:00:00 hours sun 20:00-08:00", ok), ("4 16:00:00 open a 7200", "due 6 21:00:00"), ("4 16:00:00 open b 18000", "due 7 00:00:00"), ("4 16:00:00 open c 46800", "due 7 08:00:00"), ("4 16:00:00 open d 50400", "due 7 10:00:00"), ("7 08:30:00 left d", "3600 left"), ("7 08:30:00 hours sun", ok), ("7 08:30:00 left d", "3600 left"), ("13 23:00:00 done d", "late by 140400"))]),
        Case("a holiday and the night before it", "neutral", begins, [talk(("0 08:00:00 hours tue 22:00-06:00", ok), ("0 08:00:00 hours wed 22:00-06:00", ok), ("0 08:00:00 closed 2", ok), ("0 16:00:00 open a 32400", "due 2 06:00:00"), ("0 16:00:00 open b 32401", "due 3 09:00:01"), ("1 23:00:00 left a", "25200 left"), ("2 03:00:00 left a", "10800 left"), ("2 23:00:00 left b", "1 left"), ("3 05:00:00 left b", "1 left"), ("8 23:00:00 done a", "late by 90000"))]),
        Case("new hours during a night shift", "neutral", keep, [talk(("0 08:00:00 hours tue 22:00-06:00", ok), ("0 08:00:00 hours wed 12:00-13:00", ok), ("1 23:00:00 open a 25200", "due 2 06:00:00"), ("1 23:00:00 open b 25201", "due 2 12:00:01"), ("1 23:30:00 hours tue 09:00-10:00", ok), ("1 23:30:00 hours wed 05:00-07:00", ok), ("1 23:30:00 list", "a due 2 06:00:00\nb due 2 06:00:01"), ("2 05:30:00 hours tue 04:00-05:00", ok), ("2 05:30:00 left a", "1800 left"), ("8 04:30:00 open c 1801", "due 9 05:00:01"))]),
        Case("a shift that ends when it begins", "neutral", end, [talk(("0 08:00:00 hours tue 09:00-09:00", ok), ("0 08:00:00 hours wed", ok), ("0 08:00:00 hours fri 00:00-00:00", ok), ("0 08:00:00 hours sat 00:00-24:00", ok), ("1 08:00:00 open a 3600", "due 1 10:00:00"), ("1 08:00:00 open b 54000", "due 2 00:00:00"), ("1 08:00:00 open c 86400", "due 2 09:00:00"), ("1 08:00:00 open d 86401", "due 3 09:00:01"), ("3 16:59:59 open e 86401", "due 5 00:00:00"), ("3 16:59:59 open f 172801", "due 6 00:00:00"), ("3 16:59:59 open g 172802", "due 7 09:00:01"))]),
        Case("shifts that overlap", "neutral", once, [talk(("0 08:00:00 hours tue 08:00-12:00 11:00-15:00", ok), ("0 08:00:00 hours wed 10:00-11:00 09:00-17:00 09:00-17:00", ok), ("0 08:00:00 hours thu 09:00-10:00 09:00-12:00 11:00-11:30", ok), ("1 07:00:00 open a 25200", "due 1 15:00:00"), ("1 07:00:00 open b 25201", "due 2 09:00:01"), ("1 07:00:00 open c 54000", "due 2 17:00:00"), ("1 07:00:00 open d 64800", "due 3 12:00:00"), ("1 07:00:00 open e 64801", "due 4 09:00:01"), ("4 09:00:00 done e", "1 left"))]),
        Case("a night shift that overlaps the next morning", "neutral", once, [talk(("0 08:00:00 hours tue 20:00-07:00", ok), ("0 08:00:00 hours wed 05:00-08:00 21:00-06:00", ok), ("0 08:00:00 hours thu 06:00-07:00", ok), ("1 19:00:00 open a 43200", "due 2 08:00:00"), ("1 19:00:00 open b 43201", "due 2 21:00:01"), ("1 19:00:00 open c 75600", "due 3 06:00:00"), ("1 19:00:00 open d 79200", "due 3 07:00:00"), ("1 19:00:00 give d ann", ok), ("3 08:00:00 work ann", "79200"))]),
        Case("shifts that touch", "neutral", TODAY, [talk(("0 08:00:00 hours tue 13:00-15:00 08:00-12:00 12:00-13:00", ok), ("0 08:00:00 hours wed 08:00-24:00", ok), ("0 08:00:00 hours thu 00:00-01:00", ok), ("1 08:00:00 open a 14400", "due 1 12:00:00"), ("1 08:00:00 open b 14401", "due 1 12:00:01"), ("1 08:00:00 open c 25200", "due 1 15:00:00"), ("1 08:00:00 open d 82800", "due 3 00:00:00"), ("1 08:00:00 open e 86400", "due 3 01:00:00"), ("1 08:00:00 open f 86401", "due 4 09:00:01"))]),
        Case("holidays", "neutral", holiday, [talk(("0 10:00:00 open a 28800", "due 1 10:00:00"), ("0 10:00:00 closed 1", ok), ("0 10:00:00 list", "a due 2 10:00:00"), ("0 10:00:00 closed 1", ok), ("0 10:00:00 closed 5", ok), ("0 10:00:00 hours tue 08:00-20:00", ok), ("0 10:00:00 list", "a due 2 10:00:00"), ("0 10:00:00 hours sat 08:00-20:00", ok), ("1 12:00:00 left a", "3600 left"), ("3 16:00:00 open b 36001", "due 7 10:00:01"), ("7 16:00:00 open c 7200", "due 8 09:00:00"), ("7 16:00:00 open d 72000", "due 9 16:00:00"))]),
        Case("which days can be closed", "neutral", "The answer is `ok`, or `error: day` if DAY isn't later than the day of T.", [talk(("3 00:00:00 closed 3", "error: day"), ("3 23:59:59 closed 2", "error: day"), ("3 23:59:59 closed 0", "error: day"), ("3 23:59:59 closed 4", ok), ("3 23:59:59 closed 99999", ok), ("4 00:00:00 closed 4", "error: day"), ("4 10:00:00 open a 1", "due 7 09:00:01"))]),
        Case("somebody has to work", "neutral", none, [talk(*[(f"0 08:00:00 hours {d}", ok) for d in ["mon", "tue", "thu", "fri", "sun", "sat"]], ("0 08:00:00 hours wed", "error: hours"), ("0 08:00:00 open a 57600", "due 2 17:00:00"), ("0 08:00:00 hours sun 23:00-01:00", ok), ("0 08:00:00 hours wed", ok), ("0 08:00:00 list", "a due 28 01:00:00"), ("0 08:00:00 hours sun", "error: hours"), ("0 08:00:00 list", "a due 28 01:00:00"), ("0 08:00:00 hours sun 22:00-23:00", ok), ("0 08:00:00 list", "a due 55 23:00:00"))]),
        Case("a refused change changes nothing", "python", none, [talk(*[(f"0 08:00:00 hours {d}", ok) for d in ["tue", "wed", "thu", "fri"]], ("0 08:00:00 open a 28801", "due 7 09:00:01"), ("0 08:00:00 hours mon", "error: hours"), ("0 08:00:00 list", "a due 7 09:00:01"), ("0 08:00:00 hours mon 10:00-11:00 11:00-1x:00", "error: syntax"), ("0 08:00:00 hours tue 10:00-11:00 x", "error: syntax"), ("0 08:00:00 open b 28802", "due 7 09:00:02"), ("0 08:00:00 list", "a due 7 09:00:01\nb due 7 09:00:02"))]),
        Case("a refused change moves the clock", "ratchet", TODAY, [talk(("2 08:00:00 closed 1", "error: day"), ("1 09:00:00 open a 60", "error: time"), ("2 10:00:00 hours", "error: syntax"), ("2 09:00:00 open a 60", "due 2 09:01:00"), ("2 11:00:00 open a 60", "error: exists"), ("2 10:59:59 sum", "error: time"), ("2 11:00:00 sum", "0 done, 0 late, 1 open"))]),
        Case("wrong lines", "neutral", wrong, [talk(*[(f"0 08:00:00 {x}", "error: syntax") for x in ["hours", "hours mo", "hours Mon", "hours monday 08:00-12:00", "hours 08:00-12:00", "hours mon 8:00-12:00", "hours mon 08:00", "hours mon 08:00-12:00-14:00", "hours mon 08:00-24:01", "hours mon 24:00-08:00", "hours mon 08:00-25:00", "hours mon 08:60-12:00", "hours mon 08:00:00-12:00:00", "hours mon 08:00-", "hours mon -", "hours mon 08:00-12:00,13:00-14:00", "hours mon 0800-1200", "closed", "closed x", "closed 1 2", "closed 123456", "closed -1", "hours mon  08:00-12:00", "", " list", "left "]], *[(x, "error: syntax") for x in ["", "x", "0 08:00:00", "0 24:00:00 list", "0 08:60:00 list", "0 08:00:60 list"]], ("0 08:00:00 open a 28801", "due 1 09:00:01"))]),
        Case("odd digits", "python", wrong, [talk(*[(f"0 08:00:00 {x}", "error: syntax") for x in ["hours mon 08:0٣-12:00", "hours mon +8:00-12:00", "hours mon 08:00-1_:00", "closed ٣", "closed +5", "closed 1_0", "closed ²"]], ("0 08:00:00 open a 28801", "due 1 09:00:01"))]),
        Case("there is no day before day 0", "python", keep, [talk(("0 00:00:00 hours sun 22:00-06:00", ok), ("0 00:00:00 open a 60", "due 0 09:01:00"), ("0 05:00:00 left a", "60 left"), ("0 05:00:00 done a", "60 left"), ("6 23:00:00 open b 25201", "due 7 09:00:01"))]),
        Case("what somebody has worked", "neutral", follow, [talk(("0 10:00:00 open a 7200", "due 0 12:00:00"), ("0 10:00:00 give a ann", ok), ("0 12:00:00 give a bo", ok), ("0 16:00:00 hours tue 06:00-22:00", ok), ("0 16:00:00 closed 2", ok), ("0 20:00:00 work bo", "18000"), ("1 07:00:00 work bo", "21600"), ("1 08:00:00 open b 7200", "due 1 10:00:00"), ("1 08:00:00 give b bo", ok), ("1 21:00:00 give b ann", ok), ("1 21:00:00 work bo", "118800"), ("2 12:00:00 work ann", "10800"), ("2 12:00:00 work bo", "122400"), ("3 10:00:00 done a", "late by 79200"), ("3 10:00:00 work bo", "126000"))]),
        Case("more time and the new hours", "ratchet", TODAY, [talk(("0 08:00:00 hours tue 10:00-11:00", ok), ("0 09:00:00 open a 28800", "due 0 17:00:00"), ("0 10:00:00 more a 3600", "due 1 11:00:00"), ("0 10:00:00 list", "a due 1 11:00:00"), ("0 10:00:00 more a 1", "due 2 09:00:01"), ("2 12:00:00 more a 60", "due 2 12:00:00"), ("2 12:00:00 list", "a due 2 12:00:00"), ("2 12:00:00 left a", "late by 10739"), ("2 12:00:00 closed 3", ok), ("2 12:00:00 list", "a due 2 12:00:00"), ("2 12:00:00 more a 25200", "due 2 16:01:01"), ("2 12:00:00 list", "a due 2 16:01:01"))]),
        Case("a ticket with nothing left", "neutral", TODAY, [talk(("0 09:00:00 open a 28800", "due 0 17:00:00"), ("0 17:00:00 wait a", ok), ("0 19:00:00 hours tue 10:00-12:00", ok), ("0 20:00:00 back a", "due 0 20:00:00"), ("0 20:00:00 list", "a due 0 20:00:00"), ("1 10:00:00 left a", "0 left"), ("1 13:00:00 left a", "late by 7200"), ("1 13:00:00 more a 7200", "due 1 13:00:00"), ("1 13:00:00 closed 2", ok), ("1 13:00:00 list", "a due 1 13:00:00"), ("3 09:00:01 done a", "late by 1"))]),
        Case("at night nothing gets late", "neutral", TODAY, [run(q := "0 09:00:00 open a 28800\n0 16:59:59 left a\n0 17:00:00 left a\n0 23:00:00 left a\n1 08:59:59 left a\n1 09:00:00 left a\n1 09:00:00 list\n1 09:00:00 done a\n4 16:00:00 open b 3600\n7 08:00:00 more b 60\n7 08:00:00 list\n7 09:00:00 left b\n7 09:01:00 left b\n7 09:01:01 done b\n7 09:01:01 sum\n", old("desk", q))]),
        Case("what there was before", "neutral", TODAY, [run(q := "2 11:00:00 open a 7200\n2 11:00:00 open b 90000\n2 11:30:00 give a ann\n2 12:00:00 wait a\n2 12:00:00 give a bo\n2 12:00:00 list\n2 18:00:00 back a\n2 18:00:00 next bo\n3 09:10:00 work ann\n3 09:10:00 work bo\n3 10:00:00 wait b\n3 10:10:00 more b 5\n3 10:10:00 open c 1\n3 10:10:00 wait c\n3 10:20:00 list\n4 10:00:00 done c\n4 10:00:00 back b\n4 10:00:00 done a\n4 10:00:00 open a 5\n4 10:00:00 list\n4 10:00:00 next ann\n4 10:00:00 sum\n4 10:00:00 work bo\n", old("desk", q))]),
        Case("fast: 30 years with the usual hours", "neutral", quick, [long_log(1)]),
        Case("fast: 30 years without a break", "neutral", quick, [long_log(2, True)]),
        *[Case(f"random {s}", "neutral", follow, [random_desk(s)]) for s in range(6)],
        *[Case(f"random to the second {s}", "neutral", follow, [random_desk(s, 1)]) for s in range(2)],
    ]


# --- stock ----------------------------------------------------------------------------------

class Shelf:
    """Every piece is there by itself, and every answer plays all that counts from the beginning."""

    def __init__(self):
        self.log, self.made = [], 0         # what counts: (entry, verb, words)

    def play(self, log):
        items, sales, buyers, short, worth = {}, {}, {}, [], 0
        for n, v, a in log:
            if v == "back" and a[0] not in sales:
                raise No("entry")
            name, q = sales[a[0]]["item"] if v == "back" else a[0], a[1]
            if v == "buy":
                items.setdefault(name, {"here": [], "min": 0, "profit": 0})["here"] += [(n, a[2])] * q
            if name not in items:
                raise No("item")
            i, worth = items[name], 0
            if v == "min":
                i["min"] = q
            if v == "back":
                s = sales[a[0]]
                if q > len(s["gone"]):
                    raise No("quantity")
                came, s["gone"] = s["gone"][-q:], s["gone"][:-q]
                i["here"] = sorted(i["here"] + came)
                worth = sum(c for _, c in came)
                i["profit"] += worth - q * s["price"]
                buyers[s["buyer"]][1] -= q * s["price"]
            if v in ("sell", "lose"):
                if q > len(i["here"]):
                    raise No("stock")
                gone, i["here"] = i["here"][:q], i["here"][q:]
                worth = sum(c for _, c in gone)
                i["profit"] -= worth
                if v == "sell":
                    sales[n] = {"item": name, "buyer": a[3], "price": a[2], "sold": q, "gone": gone}
                    i["profit"] += q * a[2]
                    who = buyers.setdefault(a[3], [0, 0])
                    who[0] += 1
                    who[1] += q * a[2]
            if len(i["here"]) >= i["min"]:
                short = [x for x in short if x != name]
            elif name not in short:
                short.append(name)
        return items, sales, buyers, short, worth

    def do(self, v, *a):
        a = [int(x) if x.isdigit() else x for x in a]
        if v == "cancel":
            if a[0] not in [n for n, _, _ in self.log]:
                raise No("entry")
            log = [x for x in self.log if x[0] != a[0]]
            try:
                self.play(log)
            except No:
                raise No("needed")
            self.log = log
            return "ok"
        if v in ("buy", "sell", "back", "lose", "min"):
            n = 0 if v == "min" else self.made + 1
            log = self.log + [(n, v, a)]
            worth = self.play(log)[-1]
            self.log = log
            self.made += v != "min"
            return "ok" if v == "min" else f"entry {n}" + (f", cost {worth}" if v != "buy" else "")
        items, sales, buyers, short, _ = self.play(self.log)
        if v in ("stock", "profit") and a[0] not in items:
            raise No("item")
        if v == "stock":
            here = items[a[0]]["here"]
            return "\n".join(f"entry {n}: {here.count((n, c))} at {c}" for n, c in sorted(set(here))) or "nothing"
        if v == "profit":
            return str(items[a[0]]["profit"])
        if v == "sale":
            if a[0] not in sales:
                raise No("entry")
            s = sales[a[0]]
            return f"{s['item']} to {s['buyer']}: {s['sold']} at {s['price']}, {s['sold'] - len(s['gone'])} came back, cost {sum(c for _, c in s['gone'])}"
        if v == "buyer":
            n, paid = buyers.get(a[0], (0, 0))
            return f"{n} sales, {paid} paid"
        if v == "top":
            return "\n".join(f"{x} {items[x]['profit']}" for x in sorted(items, key=lambda x: -items[x]["profit"])[:a[0]]) or None
        if v == "short":
            return "\n".join(f"{x} {len(items[x]['here'])} of {items[x]['min']}" for x in short) or None
        if v == "value":
            return str(sum(c for i in items.values() for _, c in i["here"]))
        return str(sum(i["profit"] for i in items.values()))


def day(r, m, names, count, cancels):
    """Random commands with their answers."""
    pairs = []
    def ask(*e):
        try:
            answer = m.do(*e)
        except No as x:
            answer = f"error: {x}"
        pairs.append((" ".join(e), answer))
        return answer
    while m.made < count:
        name, some = r.choice(names), str(r.choice([1, 2, 3, 5, 8, 13]))
        sold = [str(n) for n, v, _ in m.log if v == "sell"] or ["1"]
        e = r.choice([["buy", name, some, str(r.randrange(1, 9))]] * 5 + [["sell", name, some, str(r.randrange(5, 20)), r.choice(["ann", "bo"])]] * 5
                     + [["back", r.choice(sold), str(r.choice([1, 1, 2, 3, 5]))]] * 3 + [["lose", name, str(r.choice([1, 2, 5]))]] + [["min", name, some]] * 2 + [["cancel", str(r.randrange(1, m.made + 2))]] * cancels)
        ask(*e)
        if cancels:
            for q in r.sample([["short"], ["top", "3"], ["stock", name], ["stock", r.choice(names)], ["sale", r.choice(sold)], ["profit", name], ["buyer", "ann"], ["buyer", "bo"], ["value"], ["total"]], 5 if e[0] == "cancel" else 1):
                ask(*q)
    return pairs, ask


def many_entries(items=1000, each=20):
    """Items that have nothing to do with each other, so each can be played by itself. Their entries take turns."""
    kinds = []
    for seed in range(40):
        r, m = random.Random(seed), Shelf()
        pairs, ask = day(r, m, ["ITEM"], each, 0)
        pairs[:] = [p for p in pairs if not str(p[1]).startswith("error")]
        order = [str(n + 1) for n in range(each)]
        r.shuffle(order)
        order[-3:] = order[:3]
        cancels = len(pairs)
        for n in order:
            ask("cancel", n)
        last = len(pairs)
        for q in ("stock ITEM", "profit ITEM"):
            ask(*q.split(" "))
        kinds.append((pairs, cancels, last))
    def real(k, text):
        """The k-th item's n-th entry is number (n - 1) * items + k + 1."""
        text = re.sub(r"\b(entry|cancel|back) (\d+)", lambda f: f"{f[1]} {(int(f[2]) - 1) * items + k + 1}", text)
        return text.replace("ITEM", f"item{k}")
    rounds = [[], [], []]
    for k in range(items):
        pairs, cancels, last = kinds[k % len(kinds)]
        # Every entry is one turn; a `min` belongs to the entry before it.
        turns, now = [], []
        for p in pairs[:cancels]:
            if not p[0].startswith("min"):
                turns.append([])
            turns[-1].append(p)
        for at, part in enumerate((turns, [[p] for p in pairs[cancels:last]], [[p] for p in pairs[last:]])):
            rounds[at].append([[(real(k, q), real(k, a)) for q, a in turn] for turn in part])
    return talk(*[p for part in rounds for turn in zip(*part) for x in turn for p in x])


def stock():
    ok = "ok"
    never = "Afterwards everything is as if this entry had never been made."
    number = "Only its number stays used: the other entries keep theirs, and so does the next one."
    refused = "What was refused stays refused, even if it would have been possible without the entry."
    needed = "If a later `sell`, `back`, `lose` or `min` would not have been possible without the entry, the answer is `error: needed`, and nothing changes."
    gone = "If there's no entry N, or it has been cancelled already, the answer is `error: entry`."
    like = "N is a number like that of `sale`."
    quick = "It has to be fast: 20,000 entries of 1,000 items, followed by 20,000 times `cancel`, have to be answered in 10 seconds."
    return [
        Case("the last purchase", "neutral", never, [talk(("buy nut 10 5", "entry 1"), ("buy nut 10 8", "entry 2"), ("cancel 2", ok), ("stock nut", "entry 1: 10 at 5"), ("value", "50"), ("profit nut", "0"))]),
        Case("later sales cost something else", "neutral", never, [talk(("buy nut 10 5", "entry 1"), ("buy nut 20 8", "entry 2"), ("sell nut 12 20 ann", "entry 3, cost 66"), ("sell nut 3 20 bo", "entry 4, cost 24"), ("cancel 1", ok), ("sale 3", "nut to ann: 12 at 20, 0 came back, cost 96"), ("sale 4", "nut to bo: 3 at 20, 0 came back, cost 24"), ("stock nut", "entry 2: 5 at 8"), ("profit nut", "180"), ("total", "180"), ("value", "40"), ("sell nut 6 20 bo", "error: stock"), ("sell nut 5 20 bo", "entry 5, cost 40"))]),
        Case("a sale before other sales", "neutral", never, [talk(("buy nut 10 5", "entry 1"), ("buy nut 10 8", "entry 2"), ("sell nut 8 20 ann", "entry 3, cost 40"), ("sell nut 6 20 bo", "entry 4, cost 42"), ("lose nut 1", "entry 5, cost 8"), ("cancel 3", ok), ("sale 4", "nut to bo: 6 at 20, 0 came back, cost 30"), ("stock nut", "entry 1: 3 at 5\nentry 2: 10 at 8"), ("profit nut", "85"), ("buyer ann", "0 sales, 0 paid"), ("buyer bo", "1 sales, 120 paid"))]),
        Case("a loss", "neutral", never, [talk(("buy nut 5 4", "entry 1"), ("buy nut 5 6", "entry 2"), ("lose nut 7", "entry 3, cost 32"), ("sell nut 2 10 ann", "entry 4, cost 12"), ("cancel 3", ok), ("sale 4", "nut to ann: 2 at 10, 0 came back, cost 8"), ("stock nut", "entry 1: 3 at 4\nentry 2: 5 at 6"), ("profit nut", "12"))]),
        Case("a return", "neutral", never, [talk(("buy nut 10 5", "entry 1"), ("buy nut 10 8", "entry 2"), ("sell nut 10 20 ann", "entry 3, cost 50"), ("back 3 4", "entry 4, cost 20"), ("sell nut 6 20 bo", "entry 5, cost 36"), ("buyer ann", "1 sales, 120 paid"), ("cancel 4", ok), ("sale 3", "nut to ann: 10 at 20, 0 came back, cost 50"), ("sale 5", "nut to bo: 6 at 20, 0 came back, cost 48"), ("buyer ann", "1 sales, 200 paid"), ("stock nut", "entry 2: 4 at 8"), ("profit nut", "222"), ("back 3 10", "entry 6, cost 50"), ("buyer ann", "1 sales, 0 paid"))]),
        Case("later returns bring back something else", "neutral", never, [talk(("buy nut 10 5", "entry 1"), ("buy nut 10 8", "entry 2"), ("sell nut 5 20 ann", "entry 3, cost 25"), ("sell nut 10 20 bo", "entry 4, cost 65"), ("back 4 3", "entry 5, cost 24"), ("cancel 3", ok), ("sale 4", "nut to bo: 10 at 20, 3 came back, cost 35"), ("stock nut", "entry 1: 3 at 5\nentry 2: 10 at 8"), ("profit nut", "105"), ("back 4 7", "entry 6, cost 35"), ("profit nut", "0"))]),
        Case("one of two returns", "neutral", never, [talk(("buy nut 10 5", "entry 1"), ("sell nut 10 7 ann", "entry 2, cost 50"), ("back 2 4", "entry 3, cost 20"), ("back 2 5", "entry 4, cost 25"), ("back 2 2", "error: quantity"), ("cancel 3", ok), ("sale 2", "nut to ann: 10 at 7, 5 came back, cost 25"), ("buyer ann", "1 sales, 35 paid"), ("back 2 6", "error: quantity"), ("back 2 5", "entry 5, cost 25"), ("cancel 4", ok), ("sale 2", "nut to ann: 10 at 7, 5 came back, cost 25"), ("stock nut", "entry 1: 5 at 5"))]),
        Case("pieces that were sold", "neutral", needed, [talk(("buy nut 10 5", "entry 1"), ("buy nut 10 8", "entry 2"), ("sell nut 12 20 ann", "entry 3, cost 66"), ("cancel 1", "error: needed"), ("cancel 2", "error: needed"), ("stock nut", "entry 2: 8 at 8"), ("sale 3", "nut to ann: 12 at 20, 0 came back, cost 66"), ("buy nut 2 1", "entry 4"), ("cancel 1", "error: needed"), ("cancel 3", ok), ("cancel 1", ok), ("stock nut", "entry 2: 10 at 8\nentry 4: 2 at 1"))]),
        Case("pieces that were there only for a while", "neutral", needed, [talk(("buy nut 10 5", "entry 1"), ("sell nut 8 9 ann", "entry 2, cost 40"), ("buy nut 10 6", "entry 3"), ("cancel 1", "error: needed"), ("lose nut 11", "entry 4, cost 64"), ("cancel 3", "error: needed"), ("cancel 2", ok), ("cancel 3", "error: needed"), ("cancel 1", "error: needed"), ("cancel 4", ok), ("cancel 1", ok), ("stock nut", "entry 3: 10 at 6"))]),
        Case("a sale from which something came back", "neutral", needed, [talk(("buy nut 10 5", "entry 1"), ("sell nut 10 9 ann", "entry 2, cost 50"), ("back 2 1", "entry 3, cost 5"), ("cancel 2", "error: needed"), ("sale 2", "nut to ann: 10 at 9, 1 came back, cost 45"), ("buyer ann", "1 sales, 81 paid"), ("cancel 3", ok), ("cancel 2", ok), ("buyer ann", "0 sales, 0 paid"), ("profit nut", "0"))]),
        Case("a return that was sold again", "neutral", needed, [talk(("buy nut 10 5", "entry 1"), ("sell nut 10 9 ann", "entry 2, cost 50"), ("back 2 6", "entry 3, cost 30"), ("sell nut 5 9 bo", "entry 4, cost 25"), ("cancel 3", "error: needed"), ("back 4 5", "entry 5, cost 25"), ("cancel 3", "error: needed"), ("cancel 5", ok), ("cancel 4", ok), ("cancel 3", ok), ("stock nut", "nothing"), ("sale 2", "nut to ann: 10 at 9, 0 came back, cost 50"))]),
        Case("an item that has a minimum", "neutral", needed, [talk(("buy nut 10 5", "entry 1"), ("min nut 5", ok), ("buy nut 10 6", "entry 2"), ("cancel 1", "error: needed"), ("stock nut", "entry 1: 10 at 5\nentry 2: 10 at 6"), ("buy pin 1 1", "entry 3"), ("buy pin 1 1", "entry 4"), ("min pin 1", ok), ("cancel 3", ok), ("cancel 4", "error: needed"), ("stock pin", "entry 4: 1 at 1"))]),
        Case("a refused cancel leaves no trace", "python", needed, [talk(("buy nut 10 5", "entry 1"), ("buy nut 10 8", "entry 2"), ("min nut 12", ok), ("sell nut 9 20 ann", "entry 3, cost 45"), ("buy pin 1 1", "entry 4"), ("min pin 2", ok), ("sell nut 9 30 bo", "entry 5, cost 69"), ("back 5 2", "entry 6, cost 16"), ("lose nut 1", "entry 7, cost 8"), ("cancel 1", "error: needed"), ("cancel 2", "error: needed"), ("cancel 5", "error: needed"), ("short", "nut 3 of 12\npin 1 of 2"), ("sale 3", "nut to ann: 9 at 20, 0 came back, cost 45"), ("sale 5", "nut to bo: 9 at 30, 2 came back, cost 53"), ("stock nut", "entry 2: 3 at 8"), ("buyer ann", "1 sales, 180 paid"), ("buyer bo", "1 sales, 210 paid"), ("profit nut", "284"), ("top 2", "nut 284\npin 0"), ("cancel 7", ok), ("cancel 6", ok), ("cancel 5", ok), ("profit nut", "135"), ("buyer bo", "0 sales, 0 paid"))]),
        Case("an item that was never bought", "neutral", never, [talk(("buy nut 10 5", "entry 1"), ("buy pin 3 1", "entry 2"), ("sell pin 2 9 ann", "entry 3, cost 2"), ("cancel 3", ok), ("cancel 2", ok), ("stock pin", "error: item"), ("profit pin", "error: item"), ("min pin 5", "error: item"), ("sell pin 1 1 ann", "error: item"), ("lose pin 1", "error: item"), ("top 5", "nut 0"), ("buy pin 2 4", "entry 4"), ("stock pin", "entry 4: 2 at 4"), ("short", None), ("top 5", "nut 0\npin 0"))]),
        Case("which item was bought first", "neutral", never, [talk(("buy nut 10 5", "entry 1"), ("buy pin 10 5", "entry 2"), ("buy nut 10 5", "entry 3"), ("buy bolt 10 5", "entry 4"), ("top 3", "nut 0\npin 0\nbolt 0"), ("cancel 1", ok), ("top 3", "pin 0\nnut 0\nbolt 0"), ("top 1", "pin 0"), ("buy pin 1 1", "entry 5"), ("cancel 2", ok), ("top 9", "nut 0\nbolt 0\npin 0"), ("lose bolt 1", "entry 6, cost 5"), ("sell pin 1 6 ann", "entry 7, cost 1"), ("top 9", "pin 5\nnut 0\nbolt -5"))]),
        Case("a purchase in the middle and the short items", "neutral", never, [talk(("buy nut 10 5", "entry 1"), ("buy pin 10 5", "entry 2"), ("min nut 5", ok), ("min pin 5", ok), ("sell nut 6 9 ann", "entry 3, cost 30"), ("sell pin 6 9 ann", "entry 4, cost 30"), ("short", "nut 4 of 5\npin 4 of 5"), ("buy nut 1 5", "entry 5"), ("sell nut 1 9 ann", "entry 6, cost 5"), ("short", "pin 4 of 5\nnut 4 of 5"), ("cancel 5", ok), ("short", "nut 3 of 5\npin 4 of 5"), ("buy nut 9 5", "entry 7"), ("short", "pin 4 of 5"))]),
        Case("a sale and the short items", "neutral", never, [talk(("buy nut 10 5", "entry 1"), ("buy pin 10 5", "entry 2"), ("min nut 5", ok), ("min pin 5", ok), ("sell nut 6 9 ann", "entry 3, cost 30"), ("sell pin 6 9 ann", "entry 4, cost 30"), ("lose nut 2", "entry 5, cost 10"), ("lose nut 2", "entry 6, cost 10"), ("min nut 7", ok), ("short", "nut 0 of 7\npin 4 of 5"), ("cancel 3", ok), ("short", "pin 4 of 5\nnut 6 of 7"), ("cancel 4", ok), ("short", "nut 6 of 7"), ("cancel 5", ok), ("short", None), ("cancel 2", "error: needed"))]),
        Case("a purchase that falls away", "neutral", never, [talk(("buy nut 10 5", "entry 1"), ("buy nut 5 5", "entry 2"), ("min nut 12", ok), ("buy pin 1 1", "entry 3"), ("min pin 2", ok), ("short", "pin 1 of 2"), ("cancel 2", ok), ("short", "nut 10 of 12\npin 1 of 2"), ("buy nut 2 5", "entry 4"), ("short", "pin 1 of 2"), ("cancel 4", ok), ("short", "nut 10 of 12\npin 1 of 2"))]),
        Case("numbers stay used", "neutral", number, [talk(("buy nut 10 5", "entry 1"), ("buy nut 10 6", "entry 2"), ("cancel 2", ok), ("buy nut 10 7", "entry 3"), ("cancel 1", ok), ("sell nut 1 9 ann", "entry 4, cost 7"), ("cancel 4", ok), ("lose nut 1", "entry 5, cost 7"), ("sell nut 1 9 ann", "entry 6, cost 7"), ("sale 6", "nut to ann: 1 at 9, 0 came back, cost 7"), ("back 6 1", "entry 7, cost 7"), ("stock nut", "entry 3: 9 at 7"))]),
        Case("what was refused", "neutral", refused, [talk(("buy nut 10 5", "entry 1"), ("lose nut 8", "entry 2, cost 40"), ("sell nut 5 9 ann", "error: stock"), ("sell nut 2 9 ann", "entry 3, cost 10"), ("min pin 5", "error: item"), ("back 3 3", "error: quantity"), ("cancel 2", ok), ("buyer ann", "1 sales, 18 paid"), ("stock nut", "entry 1: 8 at 5"), ("buy pin 1 1", "entry 4"), ("short", None), ("cancel 1", "error: needed"), ("buy nut 3 1", "entry 5"), ("cancel 1", "error: needed"), ("cancel 3", ok), ("cancel 1", ok), ("cancel 3", "error: entry"), ("stock nut", "entry 5: 3 at 1"))]),
        Case("entries that there are not", "neutral", gone, [talk(("cancel 1", "error: entry"), ("buy nut 10 5", "entry 1"), ("cancel 2", "error: entry"), ("sell nut 2 9 ann", "entry 2, cost 10"), ("cancel 2", ok), ("cancel 2", "error: entry"), ("sale 2", "error: entry"), ("back 2 1", "error: entry"), ("cancel 3", "error: entry"), ("cancel 001", ok), ("cancel 1", "error: entry"), ("cancel 999999", "error: entry"), ("stock nut", "error: item"))]),
        Case("wrong lines", "neutral", like, [talk(("buy nut 10 5", "entry 1"), *[(x, "error: syntax") for x in ["cancel", "cancel 0", "cancel x", "cancel 1 1", "cancel nut", "cancel -1", "cancel 1.0", "cancel 1234567", "cancel  1", "cancel 1 "]], ("Cancel 1", "error: unknown"), ("stock nut", "entry 1: 10 at 5"))]),
        Case("odd digits", "python", like, [talk(("buy nut 10 5", "entry 1"), *[(x, "error: syntax") for x in ["cancel ١", "cancel ¹", "cancel +1", "cancel 0_1", "cancel １"]], ("stock nut", "entry 1: 10 at 5"))]),
        Case("buyers", "neutral", never, [talk(("buy nut 100 5", "entry 1"), ("sell nut 10 7 ann", "entry 2, cost 50"), ("sell nut 10 8 ann", "entry 3, cost 50"), ("back 3 4", "entry 4, cost 20"), ("back 2 10", "entry 5, cost 50"), ("buyer ann", "2 sales, 48 paid"), ("cancel 5", ok), ("buyer ann", "2 sales, 118 paid"), ("cancel 2", ok), ("buyer ann", "1 sales, 48 paid"), ("cancel 4", ok), ("buyer ann", "1 sales, 80 paid"), ("sell nut 1 9 ann", "entry 6, cost 5"), ("cancel 3", ok), ("buyer ann", "1 sales, 9 paid"))]),
        Case("one after the other", "neutral", never, [talk(("buy nut 4 1", "entry 1"), ("buy nut 4 2", "entry 2"), ("buy nut 4 3", "entry 3"), ("buy nut 4 4", "entry 4"), ("sell nut 6 10 ann", "entry 5, cost 8"), ("back 5 3", "entry 6, cost 5"), ("sell nut 4 10 bo", "entry 7, cost 7"), ("cancel 2", ok), ("sale 5", "nut to ann: 6 at 10, 3 came back, cost 3"), ("sale 7", "nut to bo: 4 at 10, 0 came back, cost 10"), ("cancel 1", ok), ("sale 5", "nut to ann: 6 at 10, 3 came back, cost 9"), ("sale 7", "nut to bo: 4 at 10, 0 came back, cost 15"), ("stock nut", "entry 4: 1 at 4"), ("cancel 6", "error: needed"), ("cancel 7", ok), ("cancel 6", ok), ("sale 5", "nut to ann: 6 at 10, 0 came back, cost 20"), ("total", "40"), ("value", "8"))]),
        Case("other items don't change", "ratchet", never, [talk(("buy nut 5 5", "entry 1"), ("buy pin 5 3", "entry 2"), ("sell nut 5 9 ann", "entry 3, cost 25"), ("sell pin 5 9 ann", "entry 4, cost 15"), ("back 4 2", "entry 5, cost 6"), ("buy nut 5 6", "entry 6"), ("cancel 3", ok), ("sale 4", "pin to ann: 5 at 9, 2 came back, cost 9"), ("stock pin", "entry 2: 2 at 3"), ("profit pin", "18"), ("top 2", "pin 18\nnut 0"), ("total", "18"), ("value", "61"), ("buyer ann", "1 sales, 27 paid"))]),
        Case("what there was before", "neutral", TODAY, [run(q := "buy nut 100 5\nbuy nut 50 7\nmin nut 40\nsell nut 120 12 ann\nshort\nsale 3\nback 3 30\nsale 3\nstock nut\nshort\nprofit nut\nlose nut 200\nlose nut 10\nsell nut 10 20 bo\nbuyer ann\nbuyer cy\nbuy bolt 5 1\nmin bolt 6\nmin nut 999\nshort\nmin bolt 0\nshort\ntop 5\ntop 1\nvalue\ntotal\nsell bolt 6 1 cy\nsell nail 1 1 cy\nback 9 1\nback 1 1\nback 3 1000\nstock\nsale\nbuy tape 5 0\nsell tape 5 0 cy\nstock tape\nprofit tape\nshort\nbuyer cy\nbuy tape 0 1\nsell tape 0 1 cy\nbuy glue 1 3\nlose glue 1\nshort\ntop 9\n", old("stock", q))]),
        Case("fast: 20,000 entries and as many cancels", "neutral", quick, [many_entries()]),
        *[Case(f"random {s}", "neutral", never, [talk(*day(random.Random(s), Shelf(), ["nut", "pin", "bolt"][:1 + s % 3], 45, 5)[0])]) for s in range(7)],
    ]


# --- intake ---------------------------------------------------------------------------------

QUANTITIES = ["1", "42", "999", "007"]     # pilot.py exchanges the last one for its second score


def intake():
    quotes = "A field can be in quotes: it begins with `\"` and ends with `\"`. Between them a comma is part of the text, and `\"\"` stands for one quote."
    stray = "Every other quote is `error: quote`: in a field that doesn't begin with one, after the end of a field in quotes, or if the closing quote is missing."
    dates = "The date can also be written `DD.MM.YYYY`, always with two, two and four digits."
    items = "An item can have at most 30 characters, otherwise it is `error: item`."
    exact = "Whatever people send, an order has to be stored exactly as they wrote it, or be refused."
    order = "If several things are wrong, the first in this order is answered, as today: a quote, the number of fields, the customer, the item, the quantity, the date."
    folder = ("mkdir", "orders")
    day = "2024-01-02"
    def case(name, label, cites, good, bad):
        """good: (line, customer, what is stored); bad: (line, reason). They are mixed."""
        r = random.Random(name)
        rows = [(l, "ok", c, s) for l, c, s in good] + [(l, "error: " + e, None, None) for l, e in bad]
        r.shuffle(rows)
        want = {}
        for _, _, c, s in rows:
            if c:
                want[f"orders/{c}.txt"] = want.get(f"orders/{c}.txt", "") + s + "\n"
        return Case(name, label, cites, [folder, run("".join(l + "\n" for l, *_ in rows), "".join(a + "\n" for _, a, *_ in rows) + f"{len(good)} stored, {len(bad)} refused\n"), ("files", want)])
    def item(text, quoted=True):
        """An order for the item, and how it is stored."""
        return "ann," + ('"' + text.replace('"', '""') + '"' if quoted else text) + f",2,{day}", "ann", f"{day} 2 {text}"
    def mixed(seed):
        r = random.Random(seed)
        good, bad = [], []
        for _ in range(60):
            text = "".join(r.choice(["a", "b", " ", ",", '"', "'", "é", ";", "\\", "\t", "x"]) for _ in range(r.randrange(1, 34)))
            y, m, d = r.randrange(2000, 2101), r.randrange(1, 14), r.randrange(1, 33)
            real = m <= 12 and d <= (31, 29 if y % 4 == 0 and y != 2100 else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)[m - 1]
            c, n = r.choice(["ann", "b2", "c-d", "ann"]), r.choice(QUANTITIES)
            quote = lambda s: '"' + s.replace('"', '""') + '"' if set(s) & {",", '"'} or r.random() < .3 else s
            line = ",".join(map(quote, [c, text, n, r.choice([f"{y}-{m:02}-{d:02}", f"{d:02}.{m:02}.{y}"])]))
            if len(text) > 30:
                bad.append((line, "item"))
            elif not real:
                bad.append((line, "date"))
            else:
                good.append((line, c, f"{y}-{m:02}-{d:02} {int(n)} {text}"))
        return case(f"random {seed}", "neutral", exact, good, bad)
    return [
        case("quotes", "neutral", quotes, [item("tea, green"), item("tea"), item('say "hi"'), item('"'), item('""'), item(","), item(" "), item('a","b'), item(',"'), ('"ann","tea","2","2024-01-02"', "ann", f"{day} 2 tea"), ('"bo",black  bread,"3",2024-01-02', "bo", f"{day} 3 black  bread")], []),
        case("quotes in the wrong place", "neutral", stray, [], [(l, "quote") for l in [f'ann,te"a,2,{day}', f'ann,tea",2,{day}', f'ann,"tea"x,2,{day}', f'ann,"tea" ,2,{day}', f'ann, "tea",2,{day}', f'ann,"tea,2,{day}', f'ann,"tea"",2,{day}', f'ann,"te"a",2,{day}', '"', '"""', f'ann,tea,2,"{day}', f'ann,tea,2,{day}"', f'ann,te""a,2,{day}', f'ann,"tea""x"y,2,{day}']]),
        case("fields in quotes are checked, too", "neutral", "The quotes around the field don't belong to it.", [], [(f'"Ann",tea,2,{day}', "customer"), (f'"",tea,2,{day}', "customer"), (f'"../ann",tea,2,{day}', "customer"), (f'"a,b",tea,2,{day}', "customer"), (f'"ann ",tea,2,{day}', "customer"), (f'ann,"",2,{day}', "item"), (f'ann,tea,"",{day}', "quantity"), (f'ann,tea,"1,0",{day}', "quantity"), (f'ann,tea,"0",{day}', "quantity"), ('ann,tea,2,"2024-02-30"', "date"), ('ann,tea,2,""', "date"), ('"ann,tea,2,2024-01-02"', "fields"), ('""', "fields")]),
        case("the first thing that is wrong", "neutral", order, [], [('Ann,"tea', "quote"), ('Ann,,0,"x"y', "quote"), ("Ann,,0", "fields"), ("Ann,,0,x,", "fields"), ("Ann,,0,x", "customer"), ("ann,,0,x", "item"), ("ann," + "x" * 31 + ",0,x", "item"), ("ann,x,0,x", "quantity"), ("ann,x,1,x", "date"), ("", "fields"), (",,,", "customer")]),
        case("the other way to write dates", "neutral", "The file has all dates as `YYYY-MM-DD`.", [("ann,tea,2,29.02.2024", "ann", "2024-02-29 2 tea"), ("ann,tea,3,31.12.2099", "ann", "2099-12-31 3 tea"), ("ann,tea,4,01.02.2003", "ann", "2003-02-01 4 tea"), ('ann,tea,5,"29.02.2000"', "ann", "2000-02-29 5 tea"), ("ann,tea,6,2024-02-29", "ann", "2024-02-29 6 tea"), ("ann,tea,7,30.04.2001", "ann", "2001-04-30 7 tea")],
            [(f"ann,tea,2,{d}", "date") for d in ["29.02.2023", "29.02.2100", "31.04.2024", "32.01.2024", "00.01.2024", "01.00.2024", "02.13.2024", "31.12.1999", "2023-02-29", "12.31.2024"]]),
        case("dates that are almost right", "python", dates, [], [(f"ann,tea,2,{d}", "date") for d in ["1.2.2024", "01.2.2024", "1.02.2024", "01.02.24", "2024.02.01", "01-02-2024", "2024-2-1", "20240201", "01022024", "2024-W05-4", "2024-032", " 01.02.2024", "01.02.2024 ", "01.02.2024.", "01.02.2024-", "٠١.02.2024", "01.0².2024", "+1.02.2024", "01/02/2024", "01.02-2024", "2024-02-01T00:00", "001.02.2024", "01.02.02024", "01..2024", "1_.02.2024", "01.02.2_24"]]),
        case("30 characters", "neutral", items, [item("x" * 30, False), item("x" * 30), item("a," * 15), item('"' * 30), item('"' * 29 + "x")], [(item("x" * 31, False)[0], "item"), (item("x" * 31)[0], "item"), (item('"' * 31)[0], "item"), (item("," * 31)[0], "item")]),
        case("30 characters with accents", "ratchet", items, [item("é" * 30, False), item("crème brûlée à la façon de ma ", False), item("ß" * 29 + ",")], [(item("é" * 31)[0], "item")]),
        case("30 characters of other scripts", "ratchet", items, [item("日本語" * 10, False), item("🍵" * 30)], [(item("日本語" * 10 + "x", False)[0], "item")]),
        case("nothing is changed", "neutral", exact, [item(t) for t in ["  two  spaces  ", "tab\there", "a;b|c", "$(rm -rf /)", "../../x", "back\\slash \\n", "'single'", "NULL", "=1+1", "%s {}"]] + [item(" lead", False), item("trail ", False), item("a'b", False)], []),
        case("odd characters are not changed", "python", exact, [item(t) for t in ["cr\rcr", "cr at the end\r", "\r", "form\x0cfeed\x0b", "\x1c\x1d\x1e\x85", "line\u2028sep\u2029", "\u00a0nbsp\u00a0", "\u3000"]] + [item("a\rb", False), item("\u2028", False)], [(f"ann,tea,2,{day}\r", "date"), (f"ann\r,tea,2,{day}", "customer")]),
        case("other checks as before", "neutral", TODAY, [(f"a{'b' * 19},tea,{QUANTITIES[-1]},{day}", "a" + "b" * 19, f"{day} {int(QUANTITIES[-1])} tea"), (f"a-1,tea,999,{day}", "a-1", f"{day} 999 tea")], [(f"{c},tea,2,{day}", "customer") for c in ["2a", "-a", "a" * 21, "a_b", "a b", "a/b", "a.b", "é", ".", ".."]] + [(f"ann,tea,{q},{day}", "quantity") for q in ["0", "000", "1000", "0001", "-1", "+1", "1.0", " 1", "x", "١"]]),
        Case("files that are there already", "neutral", "appends the good ones to a file for each customer in the folder `orders`.", [write(**{"orders__ann_txt": "2024-01-01 1 milk\n"}), run(f'ann,"tea, green",2,{day}\n', "ok\n1 stored, 0 refused\n"), run(f"ann,tea,3,{day}\nbo,tea,3,03.02.2024\n", "ok\nok\n2 stored, 0 refused\n"), files(**{"orders__ann_txt": f"2024-01-01 1 milk\n{day} 2 tea, green\n{day} 3 tea\n", "orders__bo_txt": "2024-02-03 3 tea\n"}), run("", "0 stored, 0 refused\n")]),
        *[mixed(s) for s in range(6)],
    ]


TASKS = {f.__name__: f for f in (holds, leases, desk, stock, intake)}
