"""Reads formulas. A formula is a tree of tuples:
("number", n), ("cell", Cell), ("minus", x), (operator, x, y), and ("call", name, [argument, ...]),
where an argument is a tree or ("area", Cell, Cell)."""
import re
from fractions import Fraction
from typing import Any

from names import Cell, Refused, cell

FUNCTIONS = ("sum", "min", "max", "avg", "count")
TOKEN = re.compile(r"(\d+(?:\.\d+)?)|(\$?[A-Z]\$?[1-9]\d?)(?![\w])|([a-z]+)|([-+*/^(),:])")
Tree = tuple[Any, ...]


def tokens(text: str) -> list[str]:
    out, at = [], 0
    text = text.replace(" ", "")
    while at < len(text):
        m = TOKEN.match(text, at)
        if not m:
            raise Refused("formula")
        out.append(m[0])
        at = m.end()
    return out


class Reader:
    def __init__(self, text: str) -> None:
        self.left = tokens(text)

    def next(self) -> str:
        return self.left[0] if self.left else ""

    def take(self, wanted: str = "") -> str:
        if not self.left or wanted and self.left[0] != wanted:
            raise Refused("formula")
        return self.left.pop(0)

    def whole(self) -> Tree:
        tree = self.sums()
        if self.left:
            raise Refused("formula")
        return tree

    def sums(self) -> Tree:
        tree = self.products()
        while self.next() in ("+", "-"):
            tree = (self.take(), tree, self.products())
        return tree

    def products(self) -> Tree:
        tree = self.signed()
        while self.next() in ("*", "/"):
            tree = (self.take(), tree, self.signed())
        return tree

    def signed(self) -> Tree:
        if self.next() == "-":
            self.take()
            return "minus", self.signed()
        return self.powers()

    def powers(self) -> Tree:
        """`^` is worked out from the right and binds more strongly than a minus before it.
        A loop instead of recursion, so that long chains can be read."""
        bases, minuses = [self.one()], []
        while self.next() == "^":
            self.take()
            n = 0
            while self.next() == "-":
                self.take()
                n += 1
            minuses.append(n)
            bases.append(self.one())
        tree = bases.pop()
        while bases:
            for _ in range(minuses.pop()):
                tree = "minus", tree
            tree = "^", bases.pop(), tree
        return tree

    def one(self) -> Tree:
        t = self.take()
        if t[0].isdigit():
            return "number", Fraction(t)
        if t[0] == "$" or t[0].isupper():
            return "cell", reference(t)
        if t == "(":
            tree = self.sums()
            self.take(")")
            return tree
        if t not in FUNCTIONS:
            raise Refused("formula")
        self.take("(")
        arguments = [self.argument()]
        while self.next() == ",":
            self.take()
            arguments.append(self.argument())
        self.take(")")
        return "call", t, arguments

    def argument(self) -> Tree:
        if self.left[1:2] == [":"]:
            a = self.take()
            self.take(":")
            return "area", reference(a), reference(self.take())
        return self.sums()


def reference(token: str) -> Cell:
    """A cell as a formula names it: a `$` only matters when the formula is copied."""
    return cell(token.replace("$", ""))


def read(text: str) -> Tree:
    return Reader(text).whole()


def cells(tree: Tree) -> list[Any]:
    """All cells that a formula names, from left to right; those of an area too."""
    from names import area
    if tree[0] == "number":
        return []
    if tree[0] == "cell":
        return [tree[1]]
    if tree[0] == "area":
        return area(tree[1], tree[2])
    parts = tree[2] if tree[0] == "call" else tree[1:]
    return [c for p in parts for c in cells(p)]
