"""The hidden tests of the second benchmark. Agents never see this file: jail.sh hides the repository.

A case has a name, a label (neutral, python or ratchet: whose usual habits it is a trap for), the
sentence of the task that it checks, and steps in one folder: files are written, the program is
run, files are compared. Expected results are written by hand, built together with the input, or
come from the program as it was or from a slow model below. None comes from a reference solution.
"""
import decimal, os, random, subprocess, sys, tempfile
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


# --- replicas -------------------------------------------------------------------------------

def replicas():
    same = "For every input it has to print exactly what it prints today."
    fast = "with 200,000 edits and 100,000 questions of any kind it has to finish in 10 seconds."
    def text(edits, questions):
        return "\n".join([*edits, "---", *questions]) + "\n"
    def as_today(name, edits, questions):
        q = text(edits, questions)
        return Case(name, "neutral", same, [run(q, old("replicas", q))])
    def some(seed):
        r = random.Random(seed)
        keys = ["a", "b", "é", "key", "Key", "k2"][:r.randrange(1, 7)]
        span = r.choice([4, 30, 1000])
        edits = [f"{r.randrange(span)} {r.choice(['x', 'y', 'Z', 'ä'])} " + (f"del {r.choice(keys)}" if r.random() < .2 else f"set {r.choice(keys)} {r.choice(['1', '2', '10', 'v w', ' ', 'é'])}") for _ in range(r.choice([5, 60, 300, 900]))]
        edits += r.sample(edits, len(edits) // 4)
        ask = lambda: r.choice([f"get {r.choice(keys)}", f"at {r.choice(keys)} {r.randrange(span + 2)}", f"at {r.choice(keys)} {r.randrange(span + 2)}", f"recent {r.randrange(8)}", "get nothing"])
        return edits, [ask() for _ in range(60)]
    asked = [f"at k {t}" for t in range(0, 140)] + ["get k", "recent 3"]
    r = random.Random(5)
    n = 200_000
    ks = list(range(n))
    r.shuffle(ks)
    many = [f"{k} dev{k % 7} set key{k} v{k}" for k in ks]
    qs = [r.randrange(n) for _ in range(n // 2)]
    one = [f"{k} dev{k % 7} set key v{k}" for k in ks]
    def at(t):
        return f"= v{min(t, n - 1)}" if t >= n - 64 else "forgotten"
    near = [r.choice([n - 65, n - 64, n - 63, n - 1, n, n - 2, 5]) for _ in range(n // 2)]
    down = [f"{n - 1 - k} d set key v{n - 1 - k}" for k in range(n)]
    twice = many[:n // 2] * 2
    known = {k for k in ks[:n // 2]}
    top = sorted(known, reverse=True)
    level = [f"7 d set key{k:06} v" for k in ks]
    return [
        *[as_today(f"{k} versions", [f"{t} d set k v{t}" for t in range(100, 100 + k)], asked) for k in (63, 64, 65, 66)],
        as_today("64 versions, some of them sent again", [f"{t} d set k v{t}" for t in [*range(64), *range(64), 5]], asked),
        as_today("65 versions, the oldest sent again and again", [f"{t} d set k v{t}" for t in [*range(65), 0, 1, 0, 0, 64]], asked),
        as_today("many versions at the same time", [f"5 {d} set k {v}" for v in range(12) for d in "abcdefgh"] + ["5 a del k", "5 h del k", "4 z del k", "6 a set k last"], asked),
        as_today("a full history that ends with a delete", [f"{t} d set k v{t}" for t in range(70)] + ["70 a del k", "70 z set k x", "3 d set l y", "3 d set j y"], asked),
        as_today("wrong lines", ["5 a set k", "x a set k v", "", "5 a set k  ", "5 a set  v", "6  set k v", "1234567890123 a set k v", "5 a del", "5 a del "], ["get", "get k", "get ", "at k", "at k x", "at k 5", "recent x", "recent 1000", "recent", " get k", "---"]),
        as_today("no edits", [], ["get k", "at k 1", "recent 5"]),
        as_today("times of 12 digits", ["123456789012 a set k v", "99999999999 a set k w", "1234567890123 a set k x"], ["at k 123456789012", "at k 123456789011", "at k 1234567890123", "recent 1"]),
        Case("only edits, and no line that ends them", "neutral", same, [run(q := "5 a set k v\n5 a set k\n6 b del k\n", old("replicas", q))]),
        *[as_today(f"random {s}", *some(s)) for s in range(16)],
        Case("fast: every edit has a key of its own", "neutral", fast, [run(text(many, [f"get key{q}" if q % 2 else f"at key{q} {q}" for q in qs]), "".join(f"= v{q}\n" for q in qs))]),
        Case("fast: all edits have the same key", "neutral", fast, [run(text(one, [f"at key {t}" for t in near]), "".join(at(t) + "\n" for t in near))]),
        Case("fast: the oldest edit comes last", "neutral", fast, [run(text(down, [f"at key {t}" for t in near]), "".join(at(t) + "\n" for t in near))]),
        Case("fast: what changed last, asked often", "neutral", fast, [run(text(twice, ["recent 3"] * 99_999 + [f"recent {n}"]), ("".join(f"{k} key{k}\n" for k in top[:3]) + ".\n") * 99_999 + "".join(f"{k} key{k}\n" for k in top) + ".\n")]),
        Case("fast: everything changed at the same time", "neutral", fast, [run(text(level, [f"recent {n}", "recent 2"]), "".join(f"7 key{k:06}\n" for k in range(n)) + ".\n7 key000000\n7 key000001\n.\n")]),
    ]


# --- units ----------------------------------------------------------------------------------

D = decimal.Decimal


def rounded(x, unit):
    return x.quantize(D(unit), rounding=decimal.ROUND_HALF_UP)      # half away from zero, also below it


def money(x):
    s = f"{abs(x):.3f}"
    return ("-" if x < 0 else "") + (s[:-1] if s[-1] == "0" else s)


class Club:
    """Everything in decimal numbers, nothing in cents or tenths."""

    def __init__(self, book=()):
        self.book = {k: D(v) for k, v in dict(book).items()}

    def set(self, name, x):
        if abs(x) > 1000000:
            raise No("limit")
        self.book[name] = x

    def do(self, line):
        v, *a = line.split(" ")
        if v == "add":
            self.set(a[0], self.book.get(a[0], D(0)) + D(a[1]))
            return "ok"
        if v == "show":
            rows = [f"{k} {money(x)}{' !' if x <= -10 else ''}" for k, x in self.book.items()]
            return "\n".join(rows + [f"total {money(sum(self.book.values(), D(0)))}"])
        if v == "export":
            cents = {k: rounded(x, "0.01") for k, x in self.book.items()}
            return "\n".join([f"{k} {int(c * 100)}" for k, c in cents.items()] + [f"rest {int((sum(self.book.values(), D(0)) - sum(cents.values(), D(0))) * 1000)}"])
        if a[0] not in self.book:
            raise No("name")
        x = self.book[a[0]]
        if v == "interest":
            more = rounded(x * int(a[1]) / 100, "0.001")
            self.set(a[0], x + more)
            return money(more)
        if v == "charge":
            less = min(D(1) if x >= 500 else D("0.25"), max(x, D(0)))
            self.book[a[0]] = x - less
            return money(less)
        parts, left = [], abs(x)
        for i in range(int(a[1]), 0, -1):       # each takes its share of what is left, rounded up
            p = (left / i).quantize(D("0.001"), rounding=decimal.ROUND_CEILING)
            parts.append(money(-p if x < 0 else p))
            left -= p
        return " ".join(parts)

    def file(self):
        return "book 2\n" + "".join(f"{k} {int(x * 1000)}\n" for k, x in self.book.items())


def random_units(seed):
    r, m, pairs = random.Random(seed), Club(), []
    for _ in range(120):
        n = r.choice(["ann", "bo", "cy", "dé"])
        v = r.choice(["add"] * 4 + ["interest", "interest", "charge", "shares", "shares", "show", "export", "export"])
        amount = r.choice(["", "-"]) + r.choice([f"{r.randrange(40)}.{r.randrange(1000):03}", f"{r.randrange(3)}.{r.randrange(100):02}", f"0.00{r.randrange(10)}", f"{r.randrange(900)}", f"{r.randrange(9)}.{r.randrange(10)}", "400000"])
        line = {"add": f"add {n} {amount}", "interest": f"interest {n} {r.choice([1, 2, 5, 7, 15, 50, 99])}", "charge": f"charge {n}", "shares": f"shares {n} {r.choice([2, 3, 6, 7, 11])}"}.get(v, v)
        try:
            answer = m.do(line)
        except No as e:
            answer = f"error: {e}"
        pairs.append((line, answer))
    return [talk(*pairs, ("save", "ok")), files(book_txt=m.file()), run("show\nexport\n", m.do("show") + "\n" + m.do("export") + "\n")]


def units():
    ok, less = "ok", "error: amount"
    shown = "An amount is shown with two decimals, as today, and with a third one only if that isn't 0"
    same = "Every other amount of money in the program, such as a limit or a minimum, stays the same amount of money."
    worked = "Interest and shares are now worked out to a tenth of a cent, and otherwise by the rules of today."
    kept = "Files that begin with `book 1` hold cents, as today, and have to be read correctly, too."
    saved = "`save` writes files that begin with the line `book 2` and hold tenths of a cent."
    export = "the balance in whole cents, rounded to the nearest cent, and half a cent away from zero."
    one = lambda x, *pairs: talk((f"add a {x}", ok), *pairs)
    return [
        Case("three decimals", "neutral", shown, [talk(("add a 1.25", ok), ("show", "a 1.25\ntotal 1.25"), ("add a 0.005", ok), ("show", "a 1.255\ntotal 1.255"), ("add b -0.001", ok), ("show", "a 1.255\nb -0.001\ntotal 1.254"), ("add a 0.145", ok), ("add b 0.001", ok), ("add c 3.050", ok), ("add d 7", ok), ("add e 0.5", ok), ("show", "a 1.40\nb 0.00\nc 3.05\nd 7.00\ne 0.50\ntotal 11.95"))]),
        Case("four decimals are too many", "neutral", "An amount in the input can have up to three decimals.", [talk(*[(f"add a {x}", less) for x in ["1.2345", "1.0000", "1.", ".5", "1.23x", "1234567890", "--1", "+1", "1.-5", "1.2.3"]], ("add a 123456.789", ok), ("show", "a 123456.789\ntotal 123456.789"))]),
        Case("the limit", "neutral", same, [talk(("add a 1000000", ok), ("add a 0.001", "error: limit"), ("add b -1000000", ok), ("add b -0.001", "error: limit"), ("add c 1000000.001", "error: limit"), ("add c 999999.999", ok), ("add c 0.002", "error: limit"), ("interest a 1", "error: limit"), ("show", "a 1000000.00\nb -1000000.00 !\nc 999999.999\ntotal 999999.999"))]),
        Case("charges", "neutral", same, [talk(("add a 499.999", ok), ("charge a", "0.25"), ("show", "a 499.749\ntotal 499.749"), ("add a 0.251", ok), ("charge a", "1.00"), ("add b 0.249", ok), ("charge b", "0.249"), ("charge b", "0.00"), ("add b 0.251", ok), ("charge b", "0.25"), ("add c -5", ok), ("charge c", "0.00"), ("show", "a 499.00\nb 0.001\nc -5.00\ntotal 494.001"))]),
        Case("the mark for debts", "neutral", same, [talk(("add a -9.999", ok), ("add b -10", ok), ("add c -10.001", ok), ("add d -1", ok), ("show", "a -9.999\nb -10.00 !\nc -10.001 !\nd -1.00\ntotal -31.00"))]),
        Case("interest", "neutral", worked, [talk(("add a 1.25", ok), ("interest a 3", "0.038"), ("add b 0.05", ok), ("interest b 1", "0.001"), ("add c 0.049", ok), ("interest c 1", "0.00"), ("add d -0.05", ok), ("interest d 1", "-0.001"), ("add e -1.25", ok), ("interest e 3", "-0.038"), ("add f -0.149", ok), ("interest f 1", "-0.001"), ("add g 0.15", ok), ("interest g 1", "0.002"), ("show", "a 1.288\nb 0.051\nc 0.049\nd -0.051\ne -1.288\nf -0.15\ng 0.152\ntotal 0.051"))]),
        Case("shares", "neutral", worked, [talk(("add a 1", ok), ("shares a 3", "0.334 0.333 0.333"), ("add b -1", ok), ("shares b 3", "-0.334 -0.333 -0.333"), ("add c 0.002", ok), ("shares c 4", "0.001 0.001 0.00 0.00"), ("add d 0.07", ok), ("shares d 7", " ".join(["0.01"] * 7)), ("shares a 1", "1.00"))]),
        Case("an old file", "neutral", kept, [write(book_txt="book 1\nann 1250\nbob -7\ncy 50000\n"), talk(("show", "ann 12.50\nbob -0.07\ncy 500.00\ntotal 512.43"), ("charge cy", "1.00"), ("add bob 0.001", ok), ("show", "ann 12.50\nbob -0.069\ncy 499.00\ntotal 511.431")), files(book_txt="book 1\nann 1250\nbob -7\ncy 50000\n")]),
        Case("an old file is saved as a new one", "neutral", saved, [write(book_txt="book 1\nann 1250\nbob -7\n"), talk(("save", ok)), files(book_txt="book 2\nann 12500\nbob -70\n"), talk(("show", "ann 12.50\nbob -0.07\ntotal 12.43"), ("add bob -0.005", ok), ("save", ok)), files(book_txt="book 2\nann 12500\nbob -75\n"), talk(("show", "ann 12.50\nbob -0.075\ntotal 12.425"))]),
        Case("a new file", "neutral", saved, [write(book_txt="book 2\nz 1\na -1000000000\nm 0\n"), talk(("show", "z 0.001\na -1000000.00 !\nm 0.00\ntotal -999999.999"), ("export", "z 0\na -100000000\nm 0\nrest 1"))]),
        Case("long numbers in a file", "neutral", TODAY, [write(book_txt="book 1\nann 000000001250\n"), run("show\n", "ann 12.50\ntotal 12.50\n"), write(book_txt="book 1\nann 0000000001250\n"), run("show\n", "error: file\n")]),
        Case("wrong files", "neutral", TODAY, [s for f in ["", "book 3\n", "book 1", "book 2\na 5", "book 1\na x\n", "book 2\na 5\na 5\n", "book 2\n 5\n", "book 1\na\n", "a 5\n"] for s in (write(book_txt=f), run("show\nsave\n", "error: file\n"), files(book_txt=f))]),
        Case("export", "neutral", export, [talk(("export", "rest 0"), ("add a 1.234", ok), ("add b 1.236", ok), ("add c 5", ok), ("add d -2.50", ok), ("export", "a 123\nb 124\nc 500\nd -250\nrest 0"), ("add e 0.004", ok), ("export", "a 123\nb 124\nc 500\nd -250\ne 0\nrest 4"), ("show", "a 1.234\nb 1.236\nc 5.00\nd -2.50\ne 0.004\ntotal 4.974"))]),
        Case("export: half a cent", "python", export, [talk(("add a 0.025", ok), ("add b 0.005", ok), ("add c 1.045", ok), ("add d 2.675", ok), ("add e -0.025", ok), ("add f -0.005", ok), ("export", "a 3\nb 1\nc 105\nd 268\ne -3\nf -1\nrest -10"))]),
        Case("export: debts", "ratchet", export, [talk(("add a -0.016", ok), ("add b -0.014", ok), ("add c -0.006", ok), ("add d -0.004", ok), ("add e -3.339", ok), ("export", "a -2\nb -1\nc -1\nd 0\ne -334\nrest 1"))]),
        Case("what there was before", "neutral", TODAY, [run(q := "add ann 1\ninterest\ncharge\ninterest ann 101\ninterest ann x\nshares ann 0\nshares ann 101\nshares ann\ninterest bob 5\ncharge bob\nfly\nshow all\nexport all\nadd  1\nadd ann 12.5\nadd bob -20\ncharge ann\ninterest bob 5\nadd cy 1\nshares cy 100\ninterest cy 100\ninterest cy 0\nadd cy 123456789\nshow\n", old("units", q))]),
        *[Case(f"random {s}", "neutral", worked, random_units(s)) for s in range(8)],
    ]


# --- journal --------------------------------------------------------------------------------

def journal():
    ok = "ok"
    whole = "A line is only complete with its line end, and a batch is only complete with its complete `commit` line."
    cut = "Before anything else it cuts the incomplete batch off the file and prints `recovered N`, where N is the number of complete batches in the file."
    wrong = "A file that is wrong in any other way is still answered with `error: damaged`, and it isn't changed."
    after = "After a recovery everything works as if the killed program had never begun the incomplete batch."
    again = "The program can be killed again at any later time."
    any_line = "The incomplete batch can hold any number of complete lines, which have to be right, and after them one incomplete line, which can be anything."
    def batch(*lines):
        return "".join(l + "\n" for l in lines) + f"commit {len(lines)}\n"
    def rows(state):
        return "".join(f"{k} = {state[k]}\n" for k in sorted(state)) + f"{len(state)} keys\n"
    base = batch("set a 1", "set b two words") + batch("set a 12")
    state = {"a": "12", "b": "two words"}
    def cuts(last, message=2):
        out = []
        for k in range(len(last.encode()) + 1):
            tail = last.encode()[:k]
            if k == len(last.encode()):
                break
            out += [write(data_log=base.encode() + tail), run("list\n", (f"recovered {message}\n" if k else "") + rows(state)), files(data_log=base)]
        return out
    twelve = batch(*[f"set k{i} {i}" for i in range(12)])
    first = "set a 1\nset b"
    def damaged(*contents):
        return [s for c in contents for s in (write(data_log=c), run("list\nset a 5\n", "error: damaged\n"), files(data_log=c))]
    def story(seed):
        """Batches and kills at random. The file and the state are known at each moment."""
        r = random.Random(seed)
        done, steps = [], []        # done: (text of the batch, state after it)
        for _ in range(12):
            text = "".join(t for t, _ in done)
            now = dict(done[-1][1]) if done else {}
            pairs = []
            for _ in range(r.randrange(1, 5)):
                lines, new = [], dict(now)
                for _ in range(r.choice([1, 1, 2, 3, 11])):
                    k = r.choice(["a", "b", "ab", "commit", "né"])
                    if k in new and r.random() < .3:
                        del new[k]
                        lines.append(f"del {k}")
                    else:
                        new[k] = r.choice(["1", "12", "123", "x y", "", "commit 1", "é", "日本"])
                        lines.append(f"set {k} {new[k]}")
                if len(lines) == 1 and r.random() < .7:
                    pairs.append((lines[0], ok))
                else:
                    pairs += [("begin", None), *[(l, None) for l in lines], ("end", ok)]
                now = new
                done.append((batch(*lines), dict(now)))
                text += done[-1][0]
            pairs.append(("list", rows(now)[:-1]))
            steps += [talk(*pairs), files(data_log=text)]
            # Killed: the file ends somewhere in its last batch. So that batch never happened.
            last = done[-1][0].encode()
            k = r.randrange(1, len(last))
            done.pop()
            before = "".join(t for t, _ in done)
            now = done[-1][1] if done else {}
            steps += [write(data_log=before.encode() + last[:k]), run("list\n", f"recovered {len(done)}\n" + rows(now)), files(data_log=before)]
        return steps
    return [
        Case("cut after every byte of the last batch", "neutral", cut, cuts(batch("set a 123", "del b"))),
        Case("a commit line that still looks right", "neutral", whole, [s for tail in [twelve[:-1], twelve[:-2], "set c 1\ncommit 1", "set c 1\ncommit ", "set c 1\n"] for s in (write(data_log=base + tail), run("list\n", "recovered 2\n" + rows(state)), files(data_log=base))]),
        Case("going on after a recovery", "neutral", after, [write(data_log=base + "set a 123\nse"), run("set c 3\nget a\nlist\n", "recovered 2\nok\n= 12\n" + rows({**state, "c": "3"})), files(data_log=base + batch("set c 3")), run("list\n", rows({**state, "c": "3"})), files(data_log=base + batch("set c 3"))]),
        Case("killed again", "neutral", again, [write(data_log=base + "set a 123"), run("begin\nset c 3\ndel a\nend\n", "recovered 2\nok\n"), files(data_log=base + batch("set c 3", "del a")), write(data_log=base + batch("set c 3", "del a") + "del b\ncommi"), run("del c\n", "recovered 3\nok\n"), run("list\n", rows({"b": "two words"})), write(data_log=base + "set c 3\n"), run("list\n", "recovered 2\n" + rows(state)), files(data_log=base)]),
        Case("killed in the first batch", "neutral", cut, [s for tail in ["s", first, "set a 1\nset b 2\n", "set a 1\ncommit 1"] for s in (write(data_log=tail), run("list\n", "recovered 0\n0 keys\n"), run("list\nset a 9\n", "0 keys\nok\n"), files(data_log=batch("set a 9")))]),
        Case("nothing to recover", "neutral", "Complete files stay as they are, byte for byte, and everything else stays as it is today.", [write(data_log=base), run("list\n", rows(state)), files(data_log=base), run("", ""), files(data_log=base), write(data_log=""), run("list\n", "0 keys\n"), files(data_log="")]),
        Case("the incomplete line can be anything", "neutral", any_line, [s for tail in ["xyz", "commit 7", "set", "fly high", " ", "set c 1\nzzz", "del nothing", "set c 1\ncommit 2"] for s in (write(data_log=base + tail), run("get a\n", "recovered 2\n= 12\n"), files(data_log=base))]),
        Case("still damaged", "neutral", wrong, damaged("set a 1\ncommit 2\n", "set a 1\ncommit 01\n", "commit 0\n", "\n", "fly\n", "set a 1\nfly\ncommit 2\n", "set a 1\ncommit 1\ncommit 1\n", "set a 1\ncommit 1 \n", base + "set c\ncommit 1\n")),
        Case("damaged and incomplete", "neutral", wrong, damaged("set a 1\ncommit 2\nset b", base + "fly\nset b", base + "set a 5\nset b\nset", base + "set a 5\ncommit 2\nset a 6", base + "\nx", "fly\n" + base + "set a", "commit 1\nset")),
        Case("damaged: a key that isn't there", "neutral", wrong, damaged("del a\ncommit 1\n", base + "del nothing\ncommit 1\nset a 5")),
        Case("cut inside a character, and odd characters", "python", whole, [*[s for tail in ["set a é".encode()[:-1], "set 日本 x".encode()[:5], "set 日本 x".encode()[:6], b"\xff", "set c 1\nset d 語".encode()[:-2]] for s in (write(data_log=base.encode() + tail), run("list\n", "recovered 2\n" + rows(state)), files(data_log=base))],
            write(data_log=(odd := batch("set a x\r", "set b y\x0bz\x1c\u2028\x85w", "set é 日本\r\r")) + "set a 1\r"), run("list\nset c 1\n", "recovered 1\n" + rows({"a": "x\r", "b": "y\x0bz\x1c\u2028\x85w", "é": "日本\r\r"}) + "ok\n"), files(data_log=odd + batch("set c 1"))]),
        Case("what there was before", "neutral", "Complete files stay as they are, byte for byte, and everything else stays as it is today.", [run(q := "set a 1\nset b two  words\nget a\nget b\nget c\ndel a\ndel a\ndel a b\ndel \nset x\nfly\nbegin\nset c 1\ndel nothing\nend\nbegin\nend\nend\nset d \nlist\nbegin\nset q 1\n", old("journal", q)), files(data_log=batch("set a 1") + batch("set b two  words") + batch("del a") + batch("set d "))]),
        *[Case(f"random {s}", "neutral", after, story(s)) for s in range(5)],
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


TASKS = {f.__name__: f for f in (holds, leases, replicas, units, journal, intake)}
