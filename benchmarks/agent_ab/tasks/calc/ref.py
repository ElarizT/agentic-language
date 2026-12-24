import re
import sys

TOKEN = re.compile(r"[ \t]*(?:([0-9]+)|([A-Za-z_][A-Za-z0-9_]*)|([-+*/%^()=]))")
MAX, MIN = 2**63 - 1, -(2**63)


class Fail(Exception):
    pass


def tokens(line):
    line = line.split("#")[0].rstrip(" \t")
    at, out = 0, []
    while at < len(line):
        m = TOKEN.match(line, at)
        if not m:
            raise Fail("syntax")
        out.append((m.lastindex, m[m.lastindex]))
        at = m.end()
    return out


class Parser:
    def __init__(self, ts):
        self.ts, self.at = ts, 0

    def sees(self, ops):
        t = self.ts[self.at] if self.at < len(self.ts) else (0, "")
        return t[1] if t[0] == 3 and t[1] in ops else ""

    def left(self, ops, sub):
        x = sub()
        while op := self.sees(ops):
            self.at += 1
            x = (op, x, sub())
        return x

    def sum(self):
        return self.left("+-", lambda: self.left("*/%", self.unary))

    def unary(self):
        if self.sees("-"):
            self.at += 1
            return ("neg", self.unary())
        if self.at >= len(self.ts):
            raise Fail("syntax")
        kind, text = self.ts[self.at]
        self.at += 1
        if kind == 3:
            if text != "(":
                raise Fail("syntax")
            x = self.sum()
            if not self.sees(")"):
                raise Fail("syntax")
            self.at += 1
        else:
            x = ("int" if kind == 1 else "name", text)
        if self.sees("^"):
            self.at += 1
            x = ("^", x, self.unary())
        return x


def fit(v):
    if not MIN <= v <= MAX:
        raise Fail("overflow")
    return v


def value(root, env):
    # A stack, because sums can be long.
    todo, vals = [(root, False)], []
    while todo:
        x, ready = todo.pop()
        op = x[0]
        if op == "int":
            vals.append(fit(int(x[1])) if len(x[1].lstrip("0")) < 20 else fit(MAX + 1))
        elif op == "name":
            if x[1] not in env:
                raise Fail("undefined " + x[1])
            vals.append(env[x[1]])
        elif not ready:
            todo.append((x, True))
            todo += [(y, False) for y in reversed(x[1:])]
        elif op == "neg":
            vals.append(fit(-vals.pop()))
        else:
            b, a = vals.pop(), vals.pop()
            vals.append(binary(op, a, b))
    return vals[0]


def binary(op, a, b):
    if op == "+":
        return fit(a + b)
    if op == "-":
        return fit(a - b)
    if op == "*":
        return fit(a * b)
    if op == "^":
        if b < 0:
            raise Fail("exponent")
        if abs(a) > 1 and b > 64:
            raise Fail("overflow")
        return fit(a ** (b if abs(a) > 1 else b % 2 + 2 * (b > 1)))
    if b == 0:
        raise Fail("division by zero")
    q = abs(a) // abs(b)
    q = q if (a < 0) == (b < 0) else -q
    return fit(q) if op == "/" else a - q * b


def main():
    env = {}
    for line in sys.stdin.read().split("\n"):
        try:
            ts = tokens(line)
            if not ts:
                continue
            name = ts[0][1] if len(ts) > 1 and ts[0][0] == 2 and ts[1] == (3, "=") else None
            p = Parser(ts[2:] if name else ts)
            x = p.sum()
            if p.at < len(p.ts):
                raise Fail("syntax")
            v = value(x, env)
            if name:
                env[name] = v
            else:
                print(v)
        except Fail as e:
            print(f"error: {e}")


main()
