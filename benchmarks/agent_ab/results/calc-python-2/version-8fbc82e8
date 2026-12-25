"""A line-oriented integer calculator.

Reads statements from standard input, one per line, and answers each one
on standard output.
"""

from __future__ import annotations

import sys
import threading
from typing import Any, Optional

INT_MIN = -(2**63)
INT_MAX = 2**63 - 1

DIGITS = frozenset("0123456789")
LETTERS = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_")
NAME_CHARS = LETTERS | DIGITS
OPERATORS = frozenset("+-*/%^()=")

Token = tuple[str, str]  # (kind, text); kind is "INT", "NAME" or "OP"
Node = tuple[Any, ...]
Env = dict[str, int]


class CalcError(Exception):
    """An error reported to the user as ``error: <message>``."""


def tokenize(line: str) -> list[Token]:
    tokens: list[Token] = []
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
            tokens.append(("INT", line[i:j]))
            i = j
        elif c in LETTERS:
            j = i
            while j < n and line[j] in NAME_CHARS:
                j += 1
            tokens.append(("NAME", line[i:j]))
            i = j
        elif c in OPERATORS:
            tokens.append(("OP", c))
            i += 1
        else:
            raise CalcError("syntax")
    return tokens


class Parser:
    """Recursive descent parser producing a small tuple-based AST.

    Grammar, loosest first:
        expr     := term (('+' | '-') term)*
        term     := unary (('*' | '/' | '%') unary)*
        unary    := '-' unary | power
        power    := primary ('^' power_rhs)?      (right associative)
        power_rhs:= '-' power_rhs | power
        primary  := INT | NAME | '(' expr ')'
    """

    def __init__(self, tokens: list[Token]) -> None:
        self.tokens = tokens
        self.pos = 0

    def _at_op(self, *ops: str) -> bool:
        if self.pos < len(self.tokens):
            kind, text = self.tokens[self.pos]
            return kind == "OP" and text in ops
        return False

    def _advance(self) -> Token:
        tok = self.tokens[self.pos]
        self.pos += 1
        return tok

    def parse_full(self) -> Node:
        node = self.expr()
        if self.pos != len(self.tokens):
            raise CalcError("syntax")
        return node

    def expr(self) -> Node:
        node = self.term()
        while self._at_op("+", "-"):
            op = self._advance()[1]
            node = ("bin", op, node, self.term())
        return node

    def term(self) -> Node:
        node = self.unary()
        while self._at_op("*", "/", "%"):
            op = self._advance()[1]
            node = ("bin", op, node, self.unary())
        return node

    def unary(self) -> Node:
        if self._at_op("-"):
            self._advance()
            return ("neg", self.unary())
        return self.power()

    def power(self) -> Node:
        base = self.primary()
        if self._at_op("^"):
            self._advance()
            return ("pow", base, self.power_rhs())
        return base

    def power_rhs(self) -> Node:
        if self._at_op("-"):
            self._advance()
            return ("neg", self.power_rhs())
        return self.power()

    def primary(self) -> Node:
        if self.pos >= len(self.tokens):
            raise CalcError("syntax")
        kind, text = self._advance()
        if kind == "INT":
            return ("num", text)
        if kind == "NAME":
            return ("var", text)
        if kind == "OP" and text == "(":
            node = self.expr()
            if not self._at_op(")"):
                raise CalcError("syntax")
            self._advance()
            return node
        raise CalcError("syntax")


def parse_statement(tokens: list[Token]) -> Optional[tuple[Optional[str], Node]]:
    """Return (target name or None, expression), or None for a blank line."""
    if not tokens:
        return None
    if len(tokens) >= 2 and tokens[0][0] == "NAME" and tokens[1] == ("OP", "="):
        return tokens[0][1], Parser(tokens[2:]).parse_full()
    return None, Parser(tokens).parse_full()


def check(v: int) -> int:
    if v < INT_MIN or v > INT_MAX:
        raise CalcError("overflow")
    return v


def literal(digits: str) -> int:
    stripped = digits.lstrip("0") or "0"
    if len(stripped) > 19:
        raise CalcError("overflow")
    return check(int(stripped))


def trunc_div(a: int, b: int) -> int:
    """Division rounding toward zero, without overflow check. b must be nonzero."""
    q = abs(a) // abs(b)
    if (a < 0) != (b < 0):
        q = -q
    return q


def power(base: int, exp: int) -> int:
    if exp < 0:
        raise CalcError("exponent")
    if base == 0:
        return 0 if exp > 0 else 1
    if base == 1:
        return 1
    if base == -1:
        return 1 if exp % 2 == 0 else -1
    # |base| >= 2: any exponent of 64 or more overflows.
    if exp >= 64:
        raise CalcError("overflow")
    return check(base**exp)


def evaluate(node: Node, env: Env) -> int:
    tag = node[0]
    if tag == "num":
        return literal(node[1])
    if tag == "var":
        name = node[1]
        if name not in env:
            raise CalcError(f"undefined {name}")
        return env[name]
    if tag == "neg":
        return check(-evaluate(node[1], env))
    if tag == "pow":
        base = evaluate(node[1], env)
        exp = evaluate(node[2], env)
        return power(base, exp)
    # binary operator: left operand, right operand, then the operator
    _, op, lnode, rnode = node
    left = evaluate(lnode, env)
    right = evaluate(rnode, env)
    if op == "+":
        return check(left + right)
    if op == "-":
        return check(left - right)
    if op == "*":
        return check(left * right)
    if right == 0:
        raise CalcError("division by zero")
    if op == "/":
        return check(trunc_div(left, right))
    # op == "%": the result has |r| < |right| and the sign of left, so it always fits.
    return left - trunc_div(left, right) * right


def answer(line: str, env: Env) -> Optional[str]:
    """Process one line; return the text to print, or None to print nothing."""
    try:
        stmt = parse_statement(tokenize(line))
    except CalcError as err:
        return f"error: {err}"
    if stmt is None:
        return None
    name, node = stmt
    try:
        value = evaluate(node, env)
    except CalcError as err:
        return f"error: {err}"
    if name is None:
        return str(value)
    env[name] = value
    return None


def main() -> None:
    data = sys.stdin.buffer.read().decode("latin-1")
    env: Env = {}
    for line in data.split("\n"):
        result = answer(line, env)
        if result is not None:
            sys.stdout.write(result + "\n")
    sys.stdout.flush()


def run() -> None:
    # Deeply nested input must not exhaust the interpreter's stack.
    sys.setrecursionlimit(1_000_000)
    threading.stack_size(256 * 1024 * 1024)
    worker = threading.Thread(target=main)
    worker.start()
    worker.join()


if __name__ == "__main__":
    run()
