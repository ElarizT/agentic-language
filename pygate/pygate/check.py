"""Runs the old and the new version on the same inputs until the time is over, and sorts what is different."""
import collections, difflib, json, os, random, re, shutil, subprocess, sys, tempfile, time
from dataclasses import dataclass

from .cases import Case
from .claims import Claims, WIDE
from .kinds import Diff, Kinds, group
from .vary import Vary, constants

WORKER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "worker.py")


def places(some, most=12):
    """[("a.py", "3-4"), ("a.py", "9"), ("b.py", "1")] -> "a.py:3-4, 9; b.py:1". The rest beyond `most` is only counted."""
    by = {}
    for f, x in some[:most]:
        by.setdefault(f, []).append(x)
    return "; ".join(f"{f}:{', '.join(xs)}" for f, xs in by.items()) + (f" and {len(some) - most} more places" if len(some) > most else "")


def spans(ns, name=lambda f, n: n, most=12):
    """[("a.py", 3), ("a.py", 4)] -> "a.py:3-4". `name`: what a line is called, if not by its number."""
    out = []
    for f, n in ns:
        if out and out[-1][0] == f and out[-1][2] == n - 1:
            out[-1][2] = n
        else:
            out.append([f, n, n])
    return places([(f, f"{name(f, a)}" + (f"-{name(f, b)}" if b > a else "")) for f, a, b in out], most)


class Worker:
    """One version, in a copy of its folder."""
    def __init__(self, folder, scratch, name, hashseed):
        self.folder, room = f"{scratch}/{name}/program", f"{scratch}/{name}/run"
        shutil.copytree(folder, self.folder, ignore=shutil.ignore_patterns(".git", "__pycache__", ".*_cache", "node_modules", ".venv"))
        os.makedirs(room)
        env = {**os.environ, "PYTHONHASHSEED": str(hashseed)}
        self.p = subprocess.Popen([sys.executable, "-X", "utf8", WORKER, self.folder, room], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8", env=env)

    def ask(self, text):
        self.p.stdin.write(text + "\n")
        self.p.stdin.flush()

    def answer(self):
        said = self.p.stdout.readline()
        if not said:
            raise RuntimeError("pygate: the process that runs the program has ended")
        said = json.loads(said)
        if said["end"].startswith("broken"):
            raise RuntimeError(f"pygate: {said['end']}")
        return said

    def close(self):
        self.p.stdin.close()
        self.p.wait()


@dataclass
class Kind:
    diff: Diff
    case: Case              # the smallest input that shows it
    claim: object           # the number of the claim whose condition holds, or None
    seen: int = 1
    after: int = 0          # inputs until it was found
    seconds: float = 0.0
    listed: bool = False    # does the claim name this kind?

    @property
    def fine(self):
        return self.claim is not None and self.listed


@dataclass
class Report:
    kinds: list
    gaps: dict              # what could not be compared: {name: what about it}
    claims: Claims
    tried: int
    seconds: float
    counts: dict            # unfinished, unstable, old crashed
    varied: dict            # how many inputs changed what
    unreached: list         # changed lines that never ran: (file, line)
    channels: dict          # what the program looks at: {name: (inputs with another one, what of it)}
    unused: list            # what it never looked at
    width: list             # for each claim, the share of all commands that its condition covers
    faster: list            # (why, holds, what was measured)
    unshown: list = ()      # words that the program compares its input with, and that are in no test
    name: object = lambda f, n: n   # what a line is called in all that is said, if not by its number

    @property
    def open_gaps(self):
        return {k: v for k, v in self.gaps.items() if k not in self.claims.gaps}

    @property
    def verdict(self):
        """differences: something is not claimed. incomplete: nothing is, but not everything could be compared. ok: neither."""
        if any(not k.fine for k in self.kinds) or any(not holds for _, holds, _ in self.faster):
            return "differences"
        return "incomplete" if self.open_gaps else "ok"


class Check:
    def __init__(self, old, new, seeds, claims=None, seconds=8.0, seed=1, limit=2.0, stop=None, missed=(), small=False, name=lambda f, n: n):
        self.start = time.time()
        if not seeds:
            raise SystemExit("pygate: there is no input to begin with. Tests that give the program its input are needed (see --cases and --pytest)")
        self.seeds, self.claims, self.limit, self.stop, self.missed = seeds, claims or Claims(), limit, stop, missed
        self.name = name
        self.small = small      # look for the smallest example also if the kind is claimed
        self.over = False       # `stop` is asked about every new kind, and ends the search
        self.until = self.start + seconds
        self.scratch = tempfile.mkdtemp(prefix="pygate-", dir="/dev/shm" if os.access("/dev/shm", os.W_OK) else None)
        self.folders = old, new
        # Two pairs work at the same time. The second old one has other hash values, so a set comes in another order.
        self.workers = {name: Worker(f, self.scratch, name, h) for name, f, h in (("old", old, 0), ("new", new, 0), ("again", old, 1), ("other", new, 1))}
        (words, commands, values), (w, c, v) = constants(old), constants(new)
        fresh = sorted((c - commands) | (set(v) - set(values)))
        words, commands, values = words | w, commands | c, {*values, *v}
        self.kinds_of = Kinds(words, commands)
        has = {w for c in seeds for t in (c.stdin, c.args, *c.argv, *(t for _, t in c.files)) for w in re.findall(r"[^\W\d][\w-]*", t)}
        self.unshown = sorted(commands - has) if commands & has else []
        self.rng = random.Random(seed)
        self.vary = Vary(self.rng, seeds, sorted(values), fresh)
        self.kinds, self.tried = {}, 0
        self.counts, self.varied = collections.Counter(), collections.Counter()
        self.touched = {"files": {}, "env": set(), "clock": set(), "outside": set(), "blocked": set(), "args": False, "stdin": False}
        self.crashes, self.absent, self.asked = collections.Counter(), collections.Counter(), []
        self.ran, self.width, self.places = set(), [0] * len(self.claims.change), 0
        self.known, self.corpus, self.groups, self.ends = set(), [], {}, collections.Counter()

    # Running

    def ask(self, names, case, limit=None, count=False):
        text = case.ask(limit or self.limit, count)
        for n in names:
            self.workers[n].ask(text)
        return [self.workers[n].answer() for n in names]

    def differ(self, case, last=False):
        """Everything that is different on this input."""
        return self.kinds_of.all(case, *self.ask(("old", "new"), case), last)

    def visible(self, case, found):
        """The differences that somebody has to look at: all in a claimed place, up to the first one that is not claimed.
        What comes after that one may only be a consequence of it."""
        for d in found:
            c = case
            if d.at == -1 and case.lines() and not case.call:
                n = self.ends[d.key] = self.ends[d.key] + 1
                if n > 5 and n % 10:            # to find out which line is the reason takes some runs
                    return
                c, d = self.placed(case, d)
            yield c, d
            if not self.claims.matches(c, d):
                return

    def placed(self, case, d):
        """What shows only at the end comes from some line: the shortest beginning that has it ends with that line."""
        ls = case.lines()
        has = lambda part, last=False: next((x for x in self.differ(part, last) if x.at == -1 and x.where == d.where), None)
        low, high = 0, len(ls)
        while high - low > 1:
            mid = (low + high) // 2
            if has(case.with_lines(ls[:mid])):
                high = mid
            else:
                low = mid
        part = case.with_lines(ls[:high])
        there = has(part, True)
        return (part, there) if there else (case, d)

    # Kinds

    def plainly(self, case, d):
        """A customer called `limit`, `3` or `a"b` makes an answer look special that isn't. If the same input with
        another name gets the same answers with the other name in them, that input is taken instead."""
        rows, ls = f"{d.old} {d.new}", [l.split(" ") for l in case.lines()]
        words = {w for l in ls for w in l}
        for i, name in enumerate(n for n in dict.fromkeys(rows.split() + re.split(r"[\s,;:()]+", rows)) if n in words and n and self.kinds_of.shape(n) != "·"):
            new = f"name{i}"
            place = lambda l, j: (self.kinds_of.verb(" ".join(l)), j)
            places = sorted({place(l, j) for l in ls for j, w in enumerate(l) if w == name and (j or len(l) == 1)})
            for some in [places] + [[p] for p in places if len(places) > 1]:
                other = [[new if w == name and place(l, j) in some else w for j, w in enumerate(l)] for l in ls]
                part = case.with_lines([" ".join(l) for l in other])
                found = next((x for x in self.differ(part, d.at == -1) if (x.verb, x.at) == (d.verb, d.at) and new in x.old + x.new and (x.old.replace(new, name), x.new.replace(new, name)) == (d.old, d.new)), None)
                if found:
                    case, d, ls = part, found, other
                    break
        return case, d

    def smaller(self, case, d, claims):
        """Leaves out what the difference doesn't need."""
        runs, stop = 0, min(self.until, time.time() + 1.5)

        def still(c):
            nonlocal runs
            runs += 1
            if runs > 80 or time.time() > stop:
                return None
            for x in self.differ(c, d.at == -1):
                its = self.claims.matches(c, x)
                if x.key == d.key and (set(its) & set(claims) or not its and not claims):
                    return c, x
                if not its:
                    return None
        ls = case.lines()
        if d.at > 0 and d.at < len(ls):
            case, d = still(case.with_lines(ls[:d.at])) or (case, d)
        size = max(1, len(case.lines()) // 2)
        while case.lines():
            i, cut = 0, False
            while i < len(case.lines()):
                ls = case.lines()
                found = still(case.with_lines(ls[:i] + ls[i + size:])) if len(ls) > size else None
                if found:
                    (case, d), cut = found, True
                else:
                    i += size
            if size == 1 and not cut or runs > 80 or time.time() > stop:
                break
            size = max(1, size // 2)
        for name in ("files", "env", "argv"):
            for x in getattr(case, name):
                case, d = still(case.but(**{name: tuple(y for y in getattr(case, name) if y != x)})) or (case, d)
        return case, d

    def known_kind(self, case, d):
        have = next((k for i in self.claims.matches(case, d) or [None] if (k := self.kinds.get((d.key, i)))), None)
        if have:
            have.seen += 1
        return have

    def take(self, case, d):
        for again in (False, True):
            case, d = self.plainly(case, d) if again else (case, d)
            have = self.known_kind(case, d)
            if have:
                return have
        # Does the old version agree with itself? With other hash values, a set comes in another order.
        one, two = self.ask(("old", "again"), case)
        if self.kinds_of.compare(case, one, two) or self.kinds_of.compare(case, two, one):
            self.counts["unstable"] += 1
            return
        if d.new == "does not finish" and self.ask(("new",), case, self.limit * 4)[0]["end"] != "slow":
            self.counts["unfinished"] += 1
            return
        after, seconds = self.tried, time.time() - self.start
        claims = self.claims.matches(case, d)
        if self.small or not any(d.id in self.claims.change[i].kinds for i in claims):
            case, d = self.smaller(case, d, claims)
            have = self.known_kind(case, d)
            if have:
                return have
            claims = self.claims.matches(case, d)
        listed = [i for i in claims if self.trusted(i, d)]
        claim = (listed or claims or [None])[0]
        self.kinds[d.key, claim] = kind = Kind(d, case, claim, 1, after, seconds, bool(listed))
        self.over |= bool(self.stop and self.stop(kind))
        return kind

    def trusted(self, i, d):
        """Does claim `i`, whose condition holds, need nobody to look at this kind any more?"""
        c = self.claims.change[i]
        return d.id in c.kinds or self.claims.narrow and self.width[i] <= WIDE * self.places

    def beyond(self, case, d, kind):
        """A claimed difference can hide another one behind it. So the input is tried once more without that line."""
        for _ in range(3):
            if not (kind and kind.fine and d.at > 0) or case.call:
                return
            ls = case.lines()
            case = case.with_lines(ls[:d.at - 1] + ls[d.at:])
            first = next(self.visible(case, self.differ(case)), None)
            if not first:
                return
            kind, (case, d) = self.take(*first), first

    # The search

    def learn(self, case, a, b):
        """Notes what the program touched, and keeps inputs that got somewhere new."""
        new = set()
        for name, r in (("old", a), ("new", b)):
            if r["touched"]:
                for k in ("env", "clock", "outside", "blocked"):
                    self.touched[k] |= set(r["touched"][k])
                for k in ("args", "stdin"):
                    self.touched[k] |= r["touched"][k]
                for f, how in r["touched"]["files"].items():
                    self.touched["files"].setdefault(f, set()).update(how)
                    self.groups.setdefault(f, group(case, f))
            new |= {(name, *x) for x in r["ran"]}
            ls = case.lines()
            for at, text in r["parts"]:
                verb = self.kinds_of.verb(ls[at - 1]) if 0 < at <= len(ls) else ""
                new |= {(name, verb, self.kinds_of.shape(row)) for row in text.split("\n")[:5]}
            new.add((name, r["end"]))
        if a["end"] == "slow":
            self.counts["unfinished"] += 1
        if a["end"].startswith("crash"):
            self.crashes[re.sub(r"'[^']*'", "...", f"{a['end'][6:]}: {a['message']}")[:120]] += 1
            name = re.search(r"FileNotFoundError.*?: '([^']+)'", f"{a['end'][6:]}: {a['message']}")
            if name:
                self.absent[name[1]] += 1
        self.ran |= {tuple(x) for x in b["ran"]}
        if not new <= self.known:
            self.known |= new
            if a["end"] != "slow" and not a["end"].startswith("crash"):     # behind a crash nothing can be compared
                self.corpus.append(case)

    def measure(self, case, a):
        """How much do the conditions cover, difference or not?"""
        ls = case.lines()
        for at, text in a["parts"]:
            if 0 < at <= len(ls):
                self.places += 1
                row = text.split("\n")[0]
                about = self.claims.about(case, Diff("answer", at, ls[at - 1], row, row, self.kinds_of.verb(ls[at - 1])))
                for i, c in enumerate(self.claims.change):
                    try:
                        self.width[i] += bool(eval(c.code, about))
                    except Exception:
                        pass

    def some(self, cases):
        """At most two inputs, at the same time."""
        pairs = (("old", "new"), ("again", "other"))
        for case, names in zip(cases, pairs):
            for n in names:
                self.workers[n].ask(case.ask(self.limit))
        for case, a, b in [(case, *(self.workers[n].answer() for n in names)) for case, names in zip(cases, pairs)]:
            self.tried += 1
            self.learn(case, a, b)
            for i, (c, d) in enumerate(self.visible(case, self.kinds_of.all(case, a, b))):
                kind = self.take(c, d)
                if i == 0:
                    self.beyond(c, d, kind)
            if self.claims.change and (self.tried % 5 == 0 or self.claims.narrow and self.tried < 100):
                self.measure(case, a)

    def run(self):
        try:
            for c in self.seeds:
                one, two = self.ask(("old", "again"), c)
                if self.kinds_of.compare(c, one, two):
                    self.counts["unstable"] += 1
                self.some([c])
            self.asked = sorted(self.touched["files"])      # by the tests themselves, not by inputs that were made up
            while time.time() < self.until and not self.over:
                r, cases = self.rng, []
                for _ in range(2):
                    base = r.choice(self.seeds) if r.random() < .35 or not self.corpus else r.choice(self.corpus[-60:]) if r.random() < .6 else r.choice(self.corpus)
                    case, way = self.vary.one(base, self.touched)
                    self.varied[way] += 1
                    cases.append(case)
                self.some(cases)
                if way == "nothing" and self.tried > len(self.seeds) + 3:
                    break
            faster = [(why, *self.is_faster()) for why in self.claims.faster]
        finally:
            for w in self.workers.values():
                w.close()
            self.unreached = self.never_ran()
            shutil.rmtree(self.scratch, ignore_errors=True)
        if self.claims.narrow:      # by now it's known how much each condition covers
            for k in self.kinds.values():
                k.listed = k.claim is not None and self.trusted(k.claim, k.diff)
        # What needs no word that is new comes first: there, nobody asked for a change.
        new = set(self.vary.fresh)
        kinds = sorted(self.kinds.values(), key=lambda k: (k.fine, bool(new & set(re.findall(r"[\w-]+", k.case.stdin + k.case.args))), k.after))
        return Report(kinds, self.gaps(), self.claims, self.tried, time.time() - self.start, dict(self.counts), dict(self.varied), self.unreached, *self.channels(), [w / max(1, self.places) for w in self.width], faster, self.unshown, self.name)

    # What could not be compared

    def channels(self):
        """What the program looks at, and what it never looked at while it ran."""
        t, used = self.touched, {}
        if any(c.call for c in self.seeds):
            used["function arguments"] = self.varied["function arguments"], sorted({c.call for c in self.seeds if c.call})
        for name, what in (("standard input", t["stdin"]), ("files", sorted({self.groups.get(f, f) for f in t["files"] if f != "."})), ("arguments", t["args"]), ("environment", sorted(t["env"])), ("clock", t["clock"])):
            if what:
                used[name] = self.varied[name], what if isinstance(what, list) else []
        return used, [n for n in ("standard input", "files", "arguments", "environment", "clock") if n not in used]

    def gaps(self):
        t, out = self.touched, {}
        shown = {f for c in self.seeds for f, _ in c.files}
        stars = {(g.rpartition("/")[0], os.path.splitext(g)[1]): g for g in self.groups.values() if "*" in g}
        alike = lambda f: stars.get((f.rpartition("/")[0], os.path.splitext(f)[1]), self.groups.get(f, f))      # also a name that was made up
        files = collections.defaultdict(set)
        for f, how in t["files"].items():
            if f != ".":
                files[alike(f)] |= how
        have = {alike(f) for f in shown} | shown
        folders = {f[:i] for f in shown for i, ch in enumerate(f) if ch == "/"}
        missing = {f: how for f, how in sorted(files.items()) if how & {"read", "look", "list"} and f not in have and f.rstrip("/") not in folders and f + "/" not in shown}
        # A name that only a made-up input asks for says nothing new if the tests themselves miss a file in the same folder.
        asked = {alike(f) for f in self.asked}
        said = {f.split("/")[0] for f in missing if f in asked and "/" in f}
        for f, how in missing.items():
            if f in asked or f.split("/")[0] not in said:
                name = next((g for g in [*self.asked, *t["files"]] if alike(g) == f), f)
                out[f"file {f}"] = f"the program {'reads' if 'read' in how else 'looks for'} {f}, and no test has such a file. {self.add(name)}"
        if t["args"] and not any(c.argv for c in self.seeds):
            out["arguments"] = "the program looks at its arguments, and no test gives it any"
        for k in sorted(t["env"]):
            if k == "*":
                out["environment"] = "the program reads the whole environment"
            elif not any(k in dict(c.env) for c in self.seeds):
                out[f"env {k}"] = f"the program reads the environment variable {k}, and no test sets it"
        if t["stdin"] and not any(c.stdin for c in self.seeds):
            out["standard input"] = "the program reads standard input, and no test gives it any"
        if t["clock"]:
            out["clock"] = "the program looks at the clock: the two versions ran at the same time, never at another one"
        for what in sorted(t["blocked"] | t["outside"]):
            what = re.sub(r"\d{3,}", "N", what)
            out[what] = f"the program {what}" + ("; that was refused, so what comes after it was not compared" if what.startswith(("writes", "starts", "uses")) else ", which no test shows")
        for what, line in self.suspicious():
            out.setdefault(what, line)
        n = sum(self.crashes.values())
        if n * 10 > self.tried:
            what, k = self.crashes.most_common(1)[0]
            name = next((f for f in self.asked if f in self.absent), next(iter(self.absent), "")) if "FileNotFoundError" in what else ""
            out["old version crashes"] = f"the old version crashes on {n} of {self.tried} inputs, so nothing after that was compared. Mostly {what.replace('...', repr(name)) if name else what}" + (f". {self.add(name)}" if name else "")
        if self.counts["unfinished"] * 10 > self.tried:
            out["old version too slow"] = f"the old version did not finish {self.counts['unfinished']} of {self.tried} inputs within {self.limit:g} s"
        if self.counts["unstable"]:
            out["changing answers"] = f"the old version does not always give the same answer to the same input ({self.counts['unstable']} times)"
        for m in self.missed:
            out[m] = m
        if len(self.unreached) * 5 > self.changed and not self.over:
            out["changed lines"] = f"{len(self.unreached)} of {self.changed} new or changed lines never ran, so nothing is known about them: {spans(self.unreached, self.name)}"
        if self.tried < 50 and not self.over:
            out["few inputs"] = f"only {self.tried} inputs were tried"
        return out

    def add(self, name):
        """How to give the program the file that it misses."""
        return f"Add it to a test, for example as tests/NAME/before/{name}" if any(c.script for c in self.seeds) else f"Let a test write {name}"

    def suspicious(self):
        """Reads the clock or random numbers in a way that can't be noticed while it runs, on a line that ran."""
        for f in sorted({f for f, _ in self.ran}):
            try:
                ls = open(os.path.join(self.folders[1], f), encoding="utf-8").read().split("\n")
            except OSError:
                continue
            for n in sorted(n for g, n in self.ran if g == f and n <= len(ls)):
                if re.search(r"\b(?:date|datetime)\.(?:now|today|utcnow)\(", ls[n - 1]):
                    yield "clock", f"the program looks at the clock ({f}:{self.name(f, n)}): the two versions ran at the same time, never at another one"
                if re.match(r"\s*(?:import|from)\s+(?:random|secrets|uuid)\b", ls[n - 1]):
                    yield "random numbers", f"the program uses random numbers ({f}:{self.name(f, n)})"

    def never_ran(self):
        """Lines that are new or changed and that no input reached."""
        out, new, self.changed = [], self.workers["new"].folder, 0
        for a, _, fs in os.walk(new):
            for f in sorted(fs):
                path = os.path.relpath(f"{a}/{f}", new)
                if not f.endswith(".py") or f.startswith("test_") or path.startswith("tests/") or not any(g == path for g, _ in self.ran):
                    continue
                read = lambda p: open(p, encoding="utf-8", errors="replace").read()
                was = read(f"{self.workers['old'].folder}/{path}").split("\n") if os.path.exists(f"{self.workers['old'].folder}/{path}") else []
                now = read(f"{a}/{f}")
                codes, have = [compile(now, path, "exec")], set()
                while codes:
                    c = codes.pop()
                    have |= {n for _, _, n in c.co_lines() if n}
                    codes += [k for k in c.co_consts if hasattr(k, "co_lines")]
                for tag, _, _, i, j in difflib.SequenceMatcher(None, was, now.split("\n"), autojunk=False).get_opcodes():
                    if tag != "equal":
                        self.changed += sum(n in have for n in range(i + 1, j + 1))
                        out += [(path, n) for n in range(i + 1, j + 1) if n in have and (path, n) not in self.ran]
        return sorted(out)

    def is_faster(self):
        """Fewer lines of Python, library included, on the tests grown to 4 and 16 times their size?"""
        found = []
        for k in (4, 16):
            a = b = 0
            for c in self.seeds:
                ls = c.lines() * k
                if self.vary.numbered:
                    ls.sort(key=lambda l: [int(x) for x in re.findall(r"\d{1,18}", l.split(" ")[0])] or [0])
                one, two = self.ask(("old", "new"), c.with_lines(ls), self.limit * 10, count=True)
                if two["end"] == "slow":
                    return False, "the new version does not finish"
                if one["end"] != "slow":
                    a, b = a + one["ran"], b + two["ran"]
            found.append((a, b))
        a, b = found[-1]
        return b * 10 < a * 9, f"{a:,} lines run before, {b:,} now"
