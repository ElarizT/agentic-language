"""Makes new inputs from the ones that the tests show, with the words and numbers that stand in the source."""
import ast, os, re

SEPARATORS = " ,\t;|:=/"
FORMS = ["0{}", "00{}", "+{}", "-{}", "{}.0", " {}", "{} "]        # other ways to write a number
ODD = ['"', "'", ",", " ", "-", ".", "0", "é", "A", "\\", "%", "٣", "\t", "\r", "\x0b", "\x85", "\u2028", "\udcff"]       # the last one is a byte that isn't UTF-8


def constants(folder):
    """What stands in the source, docstrings aside: all words, those that look like commands, and all short values."""
    words, commands, values = set(), set(), set()
    for a, ds, fs in os.walk(folder):
        ds[:] = sorted(d for d in ds if not d.startswith((".", "__")) and d != "tests")
        for f in sorted(fs):
            if not f.endswith(".py") or f.startswith("test_"):
                continue
            try:
                top = ast.parse(open(os.path.join(a, f), encoding="utf-8").read())
            except (SyntaxError, UnicodeDecodeError):
                continue
            docs = {id(n.value) for n in ast.walk(top) if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant)}
            text = lambda n: isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs
            for n in ast.walk(top):
                if text(n):
                    words |= set(re.findall(r"[^\W\d][\w-]*", n.value))
                    if 0 < len(n.value.strip()) < 25 and "\n" not in n.value:
                        values |= {n.value.strip(), *n.value.split()}
                elif isinstance(n, ast.Constant) and type(n.value) in (int, float):
                    values |= {str(n.value), str(n.value + 1)}
                # A command is something that input is compared with.
                near = n.elts if isinstance(n, (ast.Tuple, ast.List, ast.Set)) else n.keys if isinstance(n, ast.Dict) else [n.left, *n.comparators] if isinstance(n, ast.Compare) else \
                    [n.value] if isinstance(n, ast.MatchValue) else n.args if isinstance(n, ast.Call) and getattr(n.func, "attr", "") in ("startswith", "add_parser", "add_argument") else []
                commands |= {c.value.strip() for c in near if c is not None and text(c) and re.fullmatch(r"[^\W\d][\w-]*", c.value.strip())}
    return words, commands, sorted(values - {""})


class Vary:
    def __init__(self, rng, seeds, values, fresh=()):
        self.rng, self.seeds, self.values, self.fresh = rng, seeds, values, list(fresh)
        found = {int(v) for v in values if v.isascii() and v.isdigit() and len(v) < 10}
        self.limits = sorted({n for v in found for n in (v - 1, v, v + 1) if n >= 0})       # bugs like to sit next to them
        self.lengths = [n for n in self.limits if 1 < n < 1000]
        texts = [c.lines() for c in seeds] + [t.split("\n")[:-1] for c in seeds for _, t in c.files]
        self.logs = [t for t in texts if t] or [[""]]
        lines = [l for t in self.logs for l in t]
        self.weight = {s: sum(s in l for l in lines) for s in SEPARATORS}
        self.columns, self.tokens = {}, []
        for l in lines:
            for s in SEPARATORS:
                if s in l:
                    for j, t in enumerate(l.split(s)):
                        self.columns.setdefault((s, j), []).append(t)
                        if self.weight[s] * 2 > len(lines):
                            self.tokens.append(t)
        self.tokens = self.tokens or lines
        self.numbered = sum(l[:1].isdigit() for l in lines) * 2 > len(lines)

    def number(self, text):
        r = self.rng
        found = list(re.finditer(r"\d+", text))
        m = r.choice(found)
        if r.random() < .15:
            return text[:m.start()] + r.choice(FORMS).format(m[0]) + text[m.end():]
        n = int(m[0])
        if self.limits and r.random() < .4:
            return text[:m.start()] + str(r.choice(self.limits)).zfill(len(m[0])) + text[m.end():]
        n = r.choice([n + 1, max(0, n - 1), n + 10, max(0, n - 10), n * 2, n // 2, 0, 1, n * 10])
        return text[:m.start()] + str(n).zfill(len(m[0]) if r.random() < .8 else 1) + text[m.end():]

    def word(self, text, column=()):
        """Something else in the place of this word."""
        r = self.rng
        q = r.random()
        if q < .1 and self.fresh:       # a word that only the new version knows
            return r.choice(self.fresh)
        if q < .4 and column:
            return r.choice(column)
        if q < .5:
            return r.choice(self.tokens)
        if q < .68 and self.values:
            return r.choice(self.values)
        if q < .88 and re.search(r"\d", text):
            return self.number(text)
        if text and self.lengths and r.random() < .3:
            return (text * r.choice(self.lengths))[:r.choice(self.lengths)]
        i = r.randint(0, len(text))
        return r.choice([text[:i] + r.choice(ODD) + text[i:], text[:i] + text[i + 1:], text * r.choice([2, 2, 3, 8, 40]), text.upper(), ""])

    def line(self, l):
        r = self.rng
        there = [s for s in SEPARATORS if s in l]
        if not there:
            return self.word(l)
        s = r.choices(there, [self.weight[s] ** 2 + .01 for s in there])[0]
        parts = l.split(s)
        j, q = r.randrange(len(parts)), r.random()
        if q < .82:
            parts[j] = self.word(parts[j], self.columns.get((s, j), ()))
        elif q < .87:
            parts.insert(j, self.word("", self.columns.get((s, j), ())))
        elif q < .93:       # some words more, as they stand in this line or another one
            other = parts if r.random() < .5 else r.choice([l for l in r.choice(self.logs)]).split(s)
            i = r.randrange(len(other))
            parts[j + 1:j + 1] = [self.word(w) if r.random() < .3 else w for w in other[i:i + r.choice([1, 2, 2, 3])]]
        else:
            del parts[j]
        return s.join(parts)

    def text(self, ls):
        """Other lines, made from these."""
        r, ls = self.rng, list(ls)
        if r.random() < .3:
            other = r.choice(self.logs)
            ls = ls[:r.randint(0, len(ls))] + other[r.randrange(len(other) + 1):]
            if self.numbered and r.random() < .6:       # a log goes forward in time
                ls.sort(key=lambda l: [int(x) for x in re.findall(r"\d{1,18}", l.split(" ")[0])] or [0])
        for _ in range(r.choice([1, 1, 2, 3, 5, 8])):
            if not ls:
                break
            i, q = r.randrange(len(ls)), r.random()
            if q < .1:
                del ls[i]
            elif q < .2:
                ls.insert(r.randrange(len(ls) + 1), ls[i])
            elif q < .27:
                j = r.randrange(len(ls))
                ls[i], ls[j] = ls[j], ls[i]
            elif q < .5:
                ls.insert(r.randint(i, len(ls)), self.line(ls[i]))
            else:
                ls[i] = self.line(ls[i])
        return ls[:40]

    def value(self, x):
        """Another plain value of about the same kind."""
        r = self.rng
        if isinstance(x, bool):
            return not x
        if isinstance(x, (int, float)):
            return r.choice([x + 1, x - 1, -x, 0, 1, x * 2, x * 10, type(x)(r.randint(-20, 100))])
        if isinstance(x, str):
            return "\n".join(self.text(x.split("\n"))) if "\n" in x else self.line(x)
        if isinstance(x, bytes):
            return self.value(x.decode("latin-1")).encode("latin-1", "replace")
        if isinstance(x, dict):
            if not x:
                return x
            k = r.choice(list(x))
            return {a: b for a, b in x.items() if a != k} if r.random() < .2 else {**x, k: self.value(x[k])}
        if isinstance(x, (list, tuple, set)):
            l = list(x)
            if not l:
                return x
            i, q = r.randrange(len(l)), r.random()
            if isinstance(x, tuple) or q < .6:
                l[i] = self.value(l[i])
            elif q < .75:
                del l[i]
            elif q < .9:
                l.insert(r.randrange(len(l) + 1), self.value(l[i]))
            else:
                r.shuffle(l)
            return type(x)(l)
        return r.choice([None, 0, "", x])

    def one(self, base, touched):
        """A new input, and what was varied. Only what the program looks at is worth it."""
        r = self.rng
        if base.call:
            args = ast.literal_eval(base.args)
            for _ in range(r.choice([1, 1, 2, 3])):
                args = self.value(args)
            return base.but(args=repr(args)), "function arguments"
        ways = [("standard input", 6)] if base.stdin or touched["stdin"] else []
        ways += [("files", 2)] if base.files or touched["files"] else []
        ways += [("arguments", 3)] if touched["args"] else []
        ways += [("environment", 2)] if touched["env"] else []
        if not ways:
            return base, "nothing"
        way = r.choices([w for w, _ in ways], [n for _, n in ways])[0]
        if way == "standard input":
            return base.with_lines(self.text(base.lines() or r.choice(self.logs))), way
        if way == "arguments":
            argv, options = list(base.argv), [v for v in self.values if v.startswith("-")]
            q = r.random()
            if argv and q < .5:
                i = r.randrange(len(argv))
                argv[i] = self.word(argv[i], [a for c in self.seeds for a in c.argv])
            elif argv and q < .7:
                del argv[r.randrange(len(argv))]
            else:
                argv.insert(r.randint(0, len(argv)), r.choice(options) if options and r.random() < .6 else self.word(r.choice(self.tokens)))
            return base.but(argv=tuple(a.replace("\0", "") for a in argv)), way
        if way == "environment":
            env = dict(base.env)
            k = r.choice(sorted(touched["env"] - {"*"}) or sorted(env) or ["PYGATE"])
            if k in env and r.random() < .25:
                del env[k]
            else:
                env[k] = self.word(env.get(k, r.choice(self.tokens))).replace("\0", "")
            return base.but(env=tuple(sorted(env.items()))), way
        files = dict(base.files)
        names = [f for f in files if not f.endswith("/")]
        if names and r.random() < .75:
            f, q = r.choice(sorted(names)), r.random()
            if q < .1:
                del files[f]
                if "/" in f and not any(g.startswith(f.rpartition("/")[0] + "/") for g in files):
                    files[f.rpartition("/")[0] + "/"] = ""
            elif q < .17:
                files[f] = ""
            else:
                files[f] = "".join(l + "\n" for l in self.text(files[f].split("\n")[:-1] or r.choice(self.logs)))
        else:       # a file that the program asks for and that isn't there
            new = sorted(f for f in touched["files"] if f not in files and f != "." and f + "/" not in files and not any(g.startswith(f + "/") for g in files))
            if new:
                files[r.choice(new)] = "".join(l + "\n" for l in self.text(r.choice(self.logs)))
        return base.but(files=tuple(sorted(files.items()))), way
