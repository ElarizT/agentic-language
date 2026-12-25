"""A calculator: reads statements from stdin, answers each on stdout."""

import sys
import threading
from typing import Any, Optional

LO = -(1 << 63)
HI = (1 << 63) - 1

LETTERS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_"
DIGITS = "0123456789"
NAME_CHARS = LETTERS + DIGITS
OPS = "+-*/%^()="


class Syntax(Exception):
    """The line is not a statement."""


class CalcError(Exception):
    """An evaluation error; its text follows 'error: '."""


def tokenize(line: str) -> list[tuple[str, str]]:
    toks: list[tuple[str, str]] = []
    i = 0
    n = len(line)
    while i < n:
        c = line[i]
        if c == " " or c == "\t":
            i += 1
        elif c == "#":
            break
        elif c in LETTERS:
            j = i + 1
            while j < n and line[j] in NAME_CHARS:
                j += 1
            toks.append(("name", line[i:j]))
            i = j
        elif c in DIGITS:
            j = i + 1
            while j < n and line[j] in DIGITS:
                j += 1
            toks.append(("int", line[i:j]))
            i = j
        elif c in OPS:
            toks.append(("op", c))
            i += 1
        else:
            raise Syntax()
    return toks


class Parser:
    def __init__(self, toks: list[tuple[str, str]]) -> None:
        self.toks = toks
        self.pos = 0

    def at_op(self, s: str) -> bool:
        return self.pos < len(self.toks) and self.toks[self.pos] == ("op", s)

    def expr(self) -> Any:
        node = self.term()
        while self.at_op("+") or self.at_op("-"):
            op = self.toks[self.pos][1]
            self.pos += 1
            node = ("bin", op, node, self.term())
        return node

    def term(self) -> Any:
        node = self.unary()
        while self.at_op("*") or self.at_op("/") or self.at_op("%"):
            op = self.toks[self.pos][1]
            self.pos += 1
            node = ("bin", op, node, self.unary())
        return node

    def unary(self) -> Any:
        count = 0
        while self.at_op("-"):
            count += 1
            self.pos += 1
        node = self.power()
        return ("neg", count, node) if count else node

    def power(self) -> Any:
        base = self.primary()
        if self.at_op("^"):
            self.pos += 1
            return ("bin", "^", base, self.unary())
        return base

    def primary(self) -> Any:
        if self.pos >= len(self.toks):
            raise Syntax()
        kind, text = self.toks[self.pos]
        if kind == "int":
            self.pos += 1
            return ("int", text)
        if kind == "name":
            self.pos += 1
            return ("var", text)
        if self.at_op("("):
            self.pos += 1
            node = self.expr()
            if not self.at_op(")"):
                raise Syntax()
            self.pos += 1
            return node
        raise Syntax()


def parse_statement(line: str) -> Optional[tuple[Optional[str], Any]]:
    toks = tokenize(line)
    if not toks:
        return None
    target: Optional[str] = None
    if len(toks) >= 2 and toks[0][0] == "name" and toks[1] == ("op", "="):
        target = toks[0][1]
        toks = toks[2:]
    p = Parser(toks)
    node = p.expr()
    if p.pos != len(toks):
        raise Syntax()
    return target, node


def check(v: int) -> int:
    if v < LO or v > HI:
        raise CalcError("overflow")
    return v


def power(a: int, b: int) -> int:
    if b < 0:
        raise CalcError("exponent")
    if a == 0:
        return 0 if b > 0 else 1
    if a == 1:
        return 1
    if a == -1:
        return 1 if b % 2 == 0 else -1
    if b > 64:  # |a| >= 2, so 2**65 and up cannot fit
        raise CalcError("overflow")
    return check(a**b)


def evaluate(node: Any, env: dict[str, int]) -> int:
    kind = node[0]
    if kind == "int":
        digits = node[1].lstrip("0")
        if len(digits) > 19:
            raise CalcError("overflow")
        return check(int(digits or "0"))
    if kind == "var":
        name = node[1]
        if name not in env:
            raise CalcError("undefined " + name)
        return env[name]
    if kind == "neg":
        v = evaluate(node[2], env)
        for _ in range(node[1]):
            v = check(-v)
        return v
    op = node[1]
    a = evaluate(node[2], env)
    b = evaluate(node[3], env)
    if op == "+":
        return check(a + b)
    if op == "-":
        return check(a - b)
    if op == "*":
        return check(a * b)
    if op == "^":
        return power(a, b)
    if b == 0:
        raise CalcError("division by zero")
    q = abs(a) // abs(b)
    if (a < 0) != (b < 0):
        q = -q
    if op == "/":
        return check(q)
    return a - q * b


def answer(line: str, env: dict[str, int]) -> Optional[str]:
    try:
        parsed = parse_statement(line)
    except Syntax:
        return "error: syntax"
    if parsed is None:
        return None
    target, node = parsed
    try:
        value = evaluate(node, env)
    except CalcError as e:
        return f"error: {e}"
    if target is None:
        return str(value)
    env[target] = value
    return None


def process(text: str) -> str:
    """Answer a whole multi-line text; used by the tests."""
    env: dict[str, int] = {}
    out: list[str] = []
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    for line in lines:
        reply = answer(line, env)
        if reply is not None:
            out.append(reply + "\n")
    return "".join(out)


def main() -> None:
    env: dict[str, int] = {}
    for raw in sys.stdin.buffer:
        line = raw.decode("latin-1")
        if line.endswith("\n"):
            line = line[:-1]
        reply = answer(line, env)
        if reply is not None:
            sys.stdout.write(reply + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    sys.setrecursionlimit(100000)
    threading.stack_size(256 * 1024 * 1024)
    t = threading.Thread(target=main)
    t.start()
    t.join()
