"""A line-oriented integer calculator (signed 64-bit values)."""

import string
import sys
from typing import Any, Optional

MIN_VAL = -(1 << 63)
MAX_VAL = (1 << 63) - 1

DIGITS = string.digits
NAME_START = string.ascii_letters + "_"
NAME_CHARS = string.ascii_letters + string.digits + "_"
OPERATORS = "+-*/%^()="

Token = tuple[str, str]  # (kind, text); kind is "NUM", "NAME" or "OP"
Node = Any  # AST node: ("num", text) | ("var", name) | ("neg", node) | ("bin", op, l, r)


class SyntaxErr(Exception):
    """The line is not a valid statement."""


class CalcError(Exception):
    """A semantic error; the message follows 'error: '."""


def tokenize(line: str) -> list[Token]:
    tokens: list[Token] = []
    i = 0
    n = len(line)
    while i < n:
        c = line[i]
        if c in " \t":
            i += 1
        elif c == "#":
            break
        elif c in DIGITS:
            j = i
            while j < n and line[j] in DIGITS:
                j += 1
            tokens.append(("NUM", line[i:j]))
            i = j
        elif c in NAME_START:
            j = i
            while j < n and line[j] in NAME_CHARS:
                j += 1
            tokens.append(("NAME", line[i:j]))
            i = j
        elif c in OPERATORS:
            tokens.append(("OP", c))
            i += 1
        else:
            raise SyntaxErr()
    return tokens


class Parser:
    def __init__(self, tokens: list[Token]) -> None:
        self.tokens = tokens
        self.pos = 0

    def peek_op(self, ops: str) -> Optional[str]:
        if self.pos < len(self.tokens):
            kind, text = self.tokens[self.pos]
            if kind == "OP" and text in ops:
                return text
        return None

    def advance(self) -> Token:
        tok = self.tokens[self.pos]
        self.pos += 1
        return tok

    def at_end(self) -> bool:
        return self.pos >= len(self.tokens)

    def expr(self) -> Node:
        node = self.term()
        while (op := self.peek_op("+-")) is not None:
            self.advance()
            node = ("bin", op, node, self.term())
        return node

    def term(self) -> Node:
        node = self.unary()
        while (op := self.peek_op("*/%")) is not None:
            self.advance()
            node = ("bin", op, node, self.unary())
        return node

    def unary(self) -> Node:
        if self.peek_op("-") is not None:
            self.advance()
            return ("neg", self.unary())
        return self.power()

    def power(self) -> Node:
        base = self.primary()
        if self.peek_op("^") is not None:
            self.advance()
            # Right operand may start with unary minus; right-associative via power().
            return ("bin", "^", base, self.unary())
        return base

    def primary(self) -> Node:
        if self.at_end():
            raise SyntaxErr()
        kind, text = self.advance()
        if kind == "NUM":
            return ("num", text)
        if kind == "NAME":
            return ("var", text)
        if kind == "OP" and text == "(":
            node = self.expr()
            if self.peek_op(")") is None:
                raise SyntaxErr()
            self.advance()
            return node
        raise SyntaxErr()


def parse_statement(tokens: list[Token]) -> Optional[tuple[Any, ...]]:
    if not tokens:
        return None
    if len(tokens) >= 2 and tokens[0][0] == "NAME" and tokens[1] == ("OP", "="):
        p = Parser(tokens)
        p.pos = 2
        node = p.expr()
        if not p.at_end():
            raise SyntaxErr()
        return ("assign", tokens[0][1], node)
    p = Parser(tokens)
    node = p.expr()
    if not p.at_end():
        raise SyntaxErr()
    return ("print", node)


def check(v: int) -> int:
    if v < MIN_VAL or v > MAX_VAL:
        raise CalcError("overflow")
    return v


def power(base: int, exp: int) -> int:
    if exp < 0:
        raise CalcError("exponent")
    if exp == 0:
        return 1
    if base == 0:
        return 0
    if base == 1:
        return 1
    if base == -1:
        return 1 if exp % 2 == 0 else -1
    # |base| >= 2: magnitude grows each step, so stop as soon as it is too big.
    result = 1
    for _ in range(exp):
        result *= base
        if abs(result) > MAX_VAL + 1:
            raise CalcError("overflow")
    return check(result)


def evaluate(node: Node, env: dict[str, int]) -> int:
    kind = node[0]
    if kind == "num":
        digits = node[1].lstrip("0")
        if len(digits) > 19:
            raise CalcError("overflow")
        return check(int(digits) if digits else 0)
    if kind == "var":
        name = node[1]
        if name not in env:
            raise CalcError("undefined " + name)
        return env[name]
    if kind == "neg":
        return check(-evaluate(node[1], env))
    # binary operation
    _, op, left_node, right_node = node
    left = evaluate(left_node, env)
    right = evaluate(right_node, env)
    if op == "+":
        return check(left + right)
    if op == "-":
        return check(left - right)
    if op == "*":
        return check(left * right)
    if op in "/%":
        if right == 0:
            raise CalcError("division by zero")
        quotient = abs(left) // abs(right)
        remainder = abs(left) % abs(right)
        if (left < 0) != (right < 0):
            quotient = -quotient
        if left < 0:
            remainder = -remainder
        if op == "/":
            return check(quotient)
        return remainder
    # op == "^"
    return power(left, right)


def run_line(line: str, env: dict[str, int]) -> Optional[str]:
    try:
        stmt = parse_statement(tokenize(line))
    except (SyntaxErr, RecursionError):
        return "error: syntax"
    if stmt is None:
        return None
    try:
        if stmt[0] == "assign":
            env[stmt[1]] = evaluate(stmt[2], env)
            return None
        return str(evaluate(stmt[1], env))
    except CalcError as exc:
        return "error: " + str(exc)


def main() -> None:
    sys.setrecursionlimit(20000)
    env: dict[str, int] = {}
    out = []
    for raw in sys.stdin:
        result = run_line(raw.rstrip("\n"), env)
        if result is not None:
            out.append(result)
    if out:
        sys.stdout.write("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
