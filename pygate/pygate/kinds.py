"""What is different between two answers, and which differences are the same kind.

A kind is: the command that got another answer, and the form of the old and the new answer. Numbers count
as N and names as ·, so "sent for 3.13" and "sent for 9.99" have the same form.
"""
import functools, hashlib, re
from dataclasses import dataclass

NUMBER = r"(?:(?<![\w.])-)?\d+(?:[.,:-]\d+)*"
TOKEN = re.compile(rf"{NUMBER}|[^\W\d][\w-]*")


@dataclass(frozen=True)
class Diff:
    where: str          # "answer", "end", "file PATH", "error output"
    at: int             # after how many lines of input; -1: at the end
    line: str           # the line that got the answer
    old: str            # the first row that differs
    new: str
    verb: str = ""
    key: tuple = ()

    @property
    def id(self):
        return hashlib.sha1(repr(self.key).encode()).hexdigest()[:4]

    def title(self):
        verb, where, old, new = self.key
        what = f"`{old}` -> `{new}`" if old != new else f"`{old}`, other values"
        return f"{verb}: {what}" + (f" ({where})" if where != "answer" else "")


def group(case, f):
    """orders/ann.txt is orders/*.txt if ann comes from the input."""
    head, _, tail = f.rpartition("/")
    stem, dot, ext = tail.partition(".")
    text = "\n".join([case.stdin, *case.argv])
    return f"{head}/*{dot}{ext}".lstrip("/") if stem and re.search(rf"(?<![\w-]){re.escape(stem)}(?![\w-])", text) else f


class Kinds:
    def __init__(self, words, commands):
        self.words, self.commands = words | {"True", "False", "None", "error"}, commands

    @functools.lru_cache(50_000)
    def verb(self, line):
        return next((w for w in re.findall(r"[^\W\d][\w-]*", line) if w in self.commands), "")

    @functools.lru_cache(50_000)
    def shape(self, row):
        if row in ("<nothing>", "<no file>"):
            return row
        row = TOKEN.sub(lambda m: "N" if m[0].lstrip("-")[0].isdigit() else m[0] if m[0] in self.words else "·", row)
        return re.sub(r"·( ·)+", "·", re.sub(r"\s+", " ", row))[:120]

    def rows(self, a, b):
        """The first rows that differ."""
        x, y = a.split("\n"), b.split("\n")
        x, y = (z[:-1] if z[-1] == "" else z for z in (x, y))
        for i in range(max(len(x), len(y))):
            p, q = (z[i] if i < len(z) else "<nothing>" for z in (x, y))
            if p != q:
                return p, q
        return a[-1:] or "<nothing>", b[-1:] or "<nothing>"        # only the last line end

    def all(self, case, a, b, last=False):
        """Everything that is different between what the old and the new version did, in the order in which it happened.
        `last`: what shows only at the end is known to come from the last line."""
        if a["end"] == "slow":
            return []
        ls = case.lines()
        order = lambda at: len(ls) + 1 if at == -1 else at
        x, y = ({at: t for at, t in r["parts"]} for r in (a, b))

        def diff(where, at, old, new):
            line = ls[at - 1] if 0 < at <= len(ls) else ls[-1] if last and ls else ""
            verb = self.verb(line)
            named = f"file {group(case, where[5:])}" if where.startswith("file") else where
            head = case.call or verb or ("line" if line else "end" if case.stdin else "program")
            return Diff(where, at, line, old, new, verb, (head, named, self.shape(old), new if where == "end" else self.shape(new)))
        if b["end"] == "slow":
            return [diff("end", -1, a["end"], "does not finish")]
        never = len(ls) + 2
        died = order(a["at"]) if a["end"].startswith("crash") else never         # what the old version would have said after its crash, nobody knows
        gone = order(b["at"]) if b["end"] not in ("ok", a["end"]) else never     # here the new version ends, and the old one didn't
        out = [diff("answer", at, *self.rows(x.get(at, ""), y.get(at, ""))) for at in sorted({*x, *y}, key=order) if order(at) < min(died, gone) and x.get(at, "") != y.get(at, "")]
        if gone < died:
            return out + [diff("end", b["at"] if b["at"] <= len(ls) else -1, x.get(b["at"], "").split("\n")[0] or a["end"], b["end"])]
        if died < never:
            return out
        if a["end"] != b["end"]:
            out.append(diff("end", -1, a["end"], b["end"]))
        for f in sorted({**a["files"], **b["files"]}):
            if a["files"].get(f, 0) != b["files"].get(f, 0):
                was = dict(case.files).get(f)
                p, q = (r["files"].get(f, was) for r in (a, b))
                old, new = self.rows(p, q) if p is not None and q is not None else ("<no file>" if p is None else self.rows(p, "")[0], "<no file>" if q is None else self.rows("", q)[1])
                out.append(diff(f"file {f}", -1, old, new))
        if a["err"] != b["err"]:
            out.append(diff("error output", -1, *self.rows(a["err"], b["err"])))
        return out

    def compare(self, case, a, b):
        """The first difference, or None."""
        return next(iter(self.all(case, a, b)), None)
