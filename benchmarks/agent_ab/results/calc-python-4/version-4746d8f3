import sys
import threading

MAX = 2**63 - 1
MIN = -(2**63)

DIGITS = frozenset("0123456789")
NAME_START = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_")
NAME_CHARS = NAME_START | DIGITS
OPS = frozenset("+-*/%^()=")


class CalcError(Exception):
    def __init__(self, msg):
        super().__init__(msg)
        self.msg = msg


def syntax():
    return CalcError("error: syntax")


def tokenize(line):
    toks = []
    i = 0
    n = len(line)
    while i < n:
        c = line[i]
        if c == " " or c == "\t":
            i += 1
        elif c == "#":
            break
        elif c in DIGITS:
            j = i
            while j < n and line[j] in DIGITS:
                j += 1
            toks.append(("num", line[i:j]))
            i = j
        elif c in NAME_START:
            j = i
            while j < n and line[j] in NAME_CHARS:
                j += 1
            toks.append(("name", line[i:j]))
            i = j
        elif c in OPS:
            toks.append(("op", c))
            i += 1
        else:
            raise syntax()
    return toks


class Parser:
    def __init__(self, toks, pos):
        self.t = toks
        self.p = pos

    def op(self):
        if self.p < len(self.t) and self.t[self.p][0] == "op":
            return self.t[self.p][1]
        return None

    def expr(self):
        node = self.term()
        while self.op() in ("+", "-"):
            o = self.op()
            self.p += 1
            node = ("bin", o, node, self.term())
        return node

    def term(self):
        node = self.unary()
        while self.op() in ("*", "/", "%"):
            o = self.op()
            self.p += 1
            node = ("bin", o, node, self.unary())
        return node

    def unary(self):
        if self.op() == "-":
            self.p += 1
            return ("neg", self.unary())
        return self.power()

    def power(self):
        base = self.primary()
        if self.op() == "^":
            self.p += 1
            return ("pow", base, self.unary())
        return base

    def primary(self):
        if self.p >= len(self.t):
            raise syntax()
        kind, val = self.t[self.p]
        if kind == "num":
            self.p += 1
            return ("num", val)
        if kind == "name":
            self.p += 1
            return ("var", val)
        if kind == "op" and val == "(":
            self.p += 1
            e = self.expr()
            if self.op() != ")":
                raise syntax()
            self.p += 1
            return e
        raise syntax()


def overflow():
    return CalcError("error: overflow")


def check(v):
    if v < MIN or v > MAX:
        raise overflow()
    return v


def power(a, b):
    # b >= 0
    if b == 0:
        return 1
    if a == 0:
        return 0
    if a == 1:
        return 1
    if a == -1:
        return 1 if b % 2 == 0 else -1
    # |a| >= 2: overflows within 64 steps
    r = 1
    for _ in range(b):
        r = check(r * a)
    return r


def trunc_quot(a, b):
    q = abs(a) // abs(b)
    if (a < 0) != (b < 0):
        q = -q
    return q


def ev(node, env):
    k = node[0]
    if k == "num":
        s = node[1].lstrip("0") or "0"
        if len(s) > 19:
            raise overflow()
        return check(int(s))
    if k == "var":
        name = node[1]
        if name not in env:
            raise CalcError("error: undefined " + name)
        return env[name]
    if k == "neg":
        return check(-ev(node[1], env))
    if k == "pow":
        a = ev(node[1], env)
        b = ev(node[2], env)
        if b < 0:
            raise CalcError("error: exponent")
        return power(a, b)
    # binary
    o = node[1]
    a = ev(node[2], env)
    b = ev(node[3], env)
    if o == "+":
        return check(a + b)
    if o == "-":
        return check(a - b)
    if o == "*":
        return check(a * b)
    if b == 0:
        raise CalcError("error: division by zero")
    q = trunc_quot(a, b)
    if o == "/":
        return check(q)
    return a - q * b  # '%'


def run_line(line, env):
    toks = tokenize(line)
    if not toks:
        return None
    target = None
    start = 0
    if len(toks) >= 2 and toks[0][0] == "name" and toks[1] == ("op", "="):
        target = toks[0][1]
        start = 2
    p = Parser(toks, start)
    node = p.expr()
    if p.p != len(toks):
        raise syntax()
    val = ev(node, env)
    if target is None:
        return str(val)
    env[target] = val
    return None


def main():
    env = {}
    data = sys.stdin.buffer.read().decode("latin-1")
    out = []
    lines = data.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    for line in lines:
        try:
            res = run_line(line, env)
        except CalcError as e:
            res = e.msg
        if res is not None:
            out.append(res)
    if out:
        sys.stdout.write("\n".join(out) + "\n")
    sys.stdout.flush()


if __name__ == "__main__":
    sys.setrecursionlimit(1_000_000)
    threading.stack_size(256 * 1024 * 1024)
    t = threading.Thread(target=main)
    t.start()
    t.join()
