"""What the author of a change says about it, in pygate.toml:

    run = "main.py"             # the program, and the folders with its tests: in, and if needed args, env, before/
    cases = ["tests/*"]         # or, for tests that start the program or call its functions: pytest = true

    [[change]]
    why = "an order keeps the price it was made with"
    where = "verb == 'show' and any(w[0] == 'item' for w in before)"
    kinds = ["3f2a", "90c1"]

    [[gap]]
    what = "clock"
    why = "only used for the name of the log file"

    [[faster]]
    why = "no longer goes through time second by second"

A difference is claimed if `where` holds for it and its kind is listed there. With `narrow = true` at the top, kinds
need to be listed only for a condition that holds for more than a third of all commands. `where` is an expression in Python with:
line, words (the line, split at spaces), verb, before (the words of each earlier line), old and new (the first rows that
differ), where (answer, end, file PATH, error output), files, argv, env, args (of a function).
"""
import tomllib
from dataclasses import dataclass

WIDE = 1 / 3        # a condition that holds for more of all commands says too little by itself
SAFE = {f.__name__: f for f in (any, all, len, int, float, str, set, list, dict, tuple, sorted, min, max, sum, abs, range, enumerate, zip, isinstance, round)}


@dataclass
class Claim:
    why: str
    where: str
    kinds: list
    code: object = None
    failed: str = ""        # what went wrong when the condition was evaluated


class Claims:
    def __init__(self, data=None):
        data = data or {}
        unknown = set(data) - {"change", "gap", "faster", "run", "cases", "pytest", "narrow"}
        if unknown:
            raise SystemExit(f"pygate: claims can be `change`, `gap` and `faster`, not {', '.join(sorted(unknown))}")
        self.run, self.cases, self.pytest = data.get("run"), data.get("cases"), data.get("pytest", False)
        self.narrow = bool(data.get("narrow", False))
        self.change = []
        for c in data.get("change", []):
            if not str(c.get("why", "")).strip() or not str(c.get("where", "")).strip():
                raise SystemExit("pygate: every [[change]] needs `why` and `where`")
            try:
                code = compile(c["where"].strip(), "where", "eval")
            except SyntaxError as e:
                raise SystemExit(f"pygate: `where = {c['where']}`: {e.msg}")
            self.change.append(Claim(c["why"], c["where"], list(c.get("kinds", [])), code))
        for what, name in (("gap", "what"), ("gap", "why"), ("faster", "why")):
            if any(not str(x.get(name, "")).strip() for x in data.get(what, [])):
                raise SystemExit(f"pygate: every [[{what}]] needs `{name}`")
        self.gaps = {g["what"]: g["why"] for g in data.get("gap", [])}
        self.faster = [f["why"] for f in data.get("faster", [])]

    @staticmethod
    def load(path):
        with open(path, "rb") as f:
            try:
                return Claims(tomllib.load(f))
            except tomllib.TOMLDecodeError as e:
                raise SystemExit(f"pygate: {path}: {e}")

    def about(self, case, d):
        ls = case.lines()
        upto = ls[:d.at - 1] if d.at > 0 else ls[:-1] if d.line and ls and ls[-1] == d.line else ls
        return {"__builtins__": SAFE, "line": d.line, "words": d.line.split(), "verb": d.verb, "before": [l.split() for l in upto], "old": d.old, "new": d.new,
                "where": d.where, "files": dict(case.files), "argv": list(case.argv), "env": dict(case.env), "args": case.args}

    def matches(self, case, d):
        """The numbers of all claims whose condition holds."""
        out, about = [], self.about(case, d) if self.change else None
        for i, c in enumerate(self.change):
            try:
                if eval(c.code, about):
                    out.append(i)
            except Exception as e:
                c.failed = f"{type(e).__name__}: {e}"
        return out
