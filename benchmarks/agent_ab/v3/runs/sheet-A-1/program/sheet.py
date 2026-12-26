"""The cells and what is in them. A value is a number, a text, or an Error."""
import math
import re
from dataclasses import dataclass
from fractions import Fraction

from formula import Tree, cells, read
from names import Cell, Refused, area


@dataclass(frozen=True)
class Error:
    name: str


Value = Fraction | str | Error
VALUE, DIV, LOOP = Error("#value"), Error("#div"), Error("#loop")


class Sheet:
    def __init__(self) -> None:
        self.texts: dict[Cell, str] = {}        # as they were typed
        self.trees: dict[Cell, Tree] = {}       # of those that are formulas

    def set(self, at: Cell, text: str) -> None:
        tree = read(text[1:]) if text.startswith("=") else None
        self.clear(at)
        self.texts[at] = text
        if tree:
            self.trees[at] = tree

    def clear(self, at: Cell) -> None:
        self.texts.pop(at, None)
        self.trees.pop(at, None)

    def copy(self, source: Cell, target: Cell) -> None:
        """The cells in a formula move along with it."""
        if source not in self.texts:
            self.clear(target)
            return

        def moved(m: re.Match[str]) -> str:
            """A part with a $ before it stays as it is."""
            dollar_column, column, dollar_row, row = m[1], m[2], m[3], m[4]
            new_row = int(row) if dollar_row else int(row) + target.row - source.row
            new_column = ord(column) - 64 if dollar_column else ord(column) - 64 + target.column - source.column
            if not 1 <= new_row <= 99 or not 1 <= new_column <= 26:
                raise Refused("copy")
            return f"{dollar_column}{chr(64 + new_column)}{dollar_row}{new_row}"
        text = self.texts[source]
        self.set(target, re.sub(r"(\$?)([A-Z])(\$?)([1-9]\d?)", moved, text) if text.startswith("=") else text)

    def value(self, at: Cell, above: tuple[Cell, ...] = ()) -> Value:
        """What a cell shows. An empty one counts as 0. `above` are the cells that are waiting for this one."""
        if at in above:
            return LOOP
        if at in self.trees:
            return self.work_out(self.trees[at], (*above, at))
        text = self.texts.get(at, "0")
        return Fraction(text) if re.fullmatch(r"-?\d+(\.\d+)?", text, re.ASCII) else text

    def work_out(self, tree: Tree, above: tuple[Cell, ...]) -> Value:
        kind = tree[0]
        if kind == "number":
            return tree[1]
        if kind == "cell":
            return self.value(tree[1], above)
        if kind == "call":
            return self.call(tree[1], tree[2], above)
        values = [self.work_out(t, above) for t in tree[1:]]
        for v in values:
            if isinstance(v, Error):
                return v
        numbers = [v for v in values if isinstance(v, Fraction)]
        return calculate(kind, *numbers) if len(numbers) == len(values) else VALUE

    def call(self, name: str, arguments: list[Tree], above: tuple[Cell, ...]) -> Value:
        """A function. An error in an argument is its result, the first one if there are several."""
        values: list[Fraction] = []
        for a in arguments:
            if a[0] != "area":
                v = self.work_out(a, above)
                if isinstance(v, Error):
                    return v
                if isinstance(v, str):
                    return VALUE
                values.append(v)
                continue
            for c in area(a[1], a[2]):
                if c not in self.texts:          # an empty cell in an area is left out
                    continue
                v = self.value(c, above)
                if isinstance(v, Error):
                    return v
                if isinstance(v, Fraction):      # a text in an area is left out
                    values.append(v)
        if name == "count":
            return Fraction(len(values))
        if name == "sum":
            return sum(values, Fraction(0))
        if name == "avg":
            return sum(values, Fraction(0)) / len(values) if values else DIV
        if not values:
            return Fraction(0)
        return min(values) if name == "min" else max(values)

    def users(self, at: Cell) -> list[Cell]:
        """The cells whose formulas name this one."""
        return sorted(c for c, tree in self.trees.items() if at in cells(tree))


def calculate(operator: str, x: Fraction, y: Fraction = Fraction(0)) -> Value:
    if operator == "minus":
        return -x
    if operator == "+":
        return x + y
    if operator == "-":
        return x - y
    if operator == "*":
        return x * y
    if operator == "/":
        return x / y if y else DIV
    if y.denominator != 1 or abs(y) > 20 or abs(x) > 1000:
        return VALUE
    return DIV if x == 0 and y < 0 else Fraction(x ** int(y))


def shown(v: Value) -> str:
    """Numbers are rounded to two decimals, and zeros at the end are left out."""
    if isinstance(v, Error):
        return v.name
    if isinstance(v, str):
        return v
    cents = math.floor(abs(v) * 100 + Fraction(1, 2))     # a half is rounded away from zero
    cents = -cents if v < 0 else cents
    text = f"{'-' if cents < 0 else ''}{abs(cents) // 100}.{abs(cents) % 100:02}"
    return text.rstrip("0").rstrip(".")
