import sys
import threading

MIN = -(1 << 63)
MAX = (1 << 63) - 1


class CalcError(Exception):
    pass


def tokenize(line):
    toks = []
    i = 0
    n = len(line)
    while i < n:
        c = line[i]
        if c in " \t":
            i += 1
        elif c == "#":
            break
        elif "0" <= c <= "9":
            j = i
            while j < n and "0" <= line[j] <= "9":
                j += 1
            toks.append(("num", line[i:j]))
            i = j
        elif ("a" <= c <= "z") or ("A" <= c <= "Z") or c == "_":
            j = i
            while j < n and (
                ("a" <= line[j] <= "z")
                or ("A" <= line[j] <= "Z")
                or ("0" <= line[j] <= "9")
                or line[j] == "_"
            ):
                j += 1
            toks.append(("name", line[i:j]))
            i = j
        elif c in "+-*/%^()=":
            toks.append(("op", c))
            i += 1
        else:
            raise CalcError("syntax")
    return toks


class Parser:
    def __init__(self, toks, pos):
        self.toks = toks
        self.pos = pos

    def peek_op(self):
        if self.pos < len(self.toks) and self.toks[self.pos][0] == "op":
            return self.toks[self.pos][1]
        return None

    def expr_all(self):
        node = self.expr()
        if self.pos != len(self.toks):
            raise CalcError("syntax")
        return node

    def expr(self):
        node = self.term()
        while self.peek_op() in ("+", "-"):
            op = self.peek_op()
            self.pos += 1
            node = ("bin", op, node, self.term())
        return node

    def term(self):
        node = self.unary()
        while self.peek_op() in ("*", "/", "%"):
            op = self.peek_op()
            self.pos += 1
            node = ("bin", op, node, self.unary())
        return node

    def unary(self):
        if self.peek_op() == "-":
            self.pos += 1
            return ("neg", self.unary())
        return self.power()

    def power(self):
        base = self.primary()
        if self.peek_op() == "^":
            self.pos += 1
            return ("bin", "^", base, self.power_rhs())
        return base

    def power_rhs(self):
        if self.peek_op() == "-":
            self.pos += 1
            return ("neg", self.power_rhs())
        return self.power()

    def primary(self):
        if self.pos >= len(self.toks):
            raise CalcError("syntax")
        kind, val = self.toks[self.pos]
        if kind == "num":
            self.pos += 1
            return ("num", val)
        if kind == "name":
            self.pos += 1
            return ("var", val)
        if kind == "op" and val == "(":
            self.pos += 1
            node = self.expr()
            if self.peek_op() != ")":
                raise CalcError("syntax")
            self.pos += 1
            return node
        raise CalcError("syntax")


def parse_line(line):
    toks = tokenize(line)
    if not toks:
        return None
    if len(toks) >= 2 and toks[0][0] == "name" and toks[1] == ("op", "="):
        node = Parser(toks, 2).expr_all()
        return ("assign", toks[0][1], node)
    return ("print", Parser(toks, 0).expr_all())


def check(v):
    if v < MIN or v > MAX:
        raise CalcError("overflow")
    return v


def evaluate(node, env):
    kind = node[0]
    if kind == "num":
        s = node[1].lstrip("0")
        if len(s) > 19:
            raise CalcError("overflow")
        return check(int(s) if s else 0)
    if kind == "var":
        if node[1] not in env:
            raise CalcError("undefined " + node[1])
        return env[node[1]]
    if kind == "neg":
        return check(-evaluate(node[1], env))
    op = node[1]
    lhs = evaluate(node[2], env)
    rhs = evaluate(node[3], env)
    if op == "+":
        return check(lhs + rhs)
    if op == "-":
        return check(lhs - rhs)
    if op == "*":
        return check(lhs * rhs)
    if op == "/":
        if rhs == 0:
            raise CalcError("division by zero")
        q = abs(lhs) // abs(rhs)
        if (lhs < 0) != (rhs < 0):
            q = -q
        return check(q)
    if op == "%":
        if rhs == 0:
            raise CalcError("division by zero")
        m = abs(lhs) % abs(rhs)
        if lhs < 0:
            m = -m
        return m
    # op == "^"
    if rhs < 0:
        raise CalcError("exponent")
    if lhs == 0:
        return 1 if rhs == 0 else 0
    if lhs == 1:
        return 1
    if lhs == -1:
        return 1 if rhs % 2 == 0 else -1
    if rhs > 64:
        raise CalcError("overflow")
    return check(lhs ** rhs)


def run():
    env = {}
    out = []
    data = sys.stdin.buffer.read().decode("latin-1")
    for line in data.split("\n"):
        try:
            st = parse_line(line)
            if st is None:
                continue
            if st[0] == "assign":
                env[st[1]] = evaluate(st[2], env)
            else:
                out.append(str(evaluate(st[1], env)) + "\n")
        except CalcError as e:
            out.append("error: " + str(e) + "\n")
    sys.stdout.write("".join(out))
    sys.stdout.flush()


def main():
    # Deeply nested input needs a large recursion budget and stack.
    sys.setrecursionlimit(1000000)
    threading.stack_size(256 * 1024 * 1024)
    t = threading.Thread(target=run)
    t.start()
    t.join()


if __name__ == "__main__":
    main()
