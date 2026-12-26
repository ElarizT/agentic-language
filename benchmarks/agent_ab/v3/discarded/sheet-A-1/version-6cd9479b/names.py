"""The names of cells: A1 to Z99."""
from dataclasses import dataclass


class Refused(Exception):
    """A command that can't be carried out; the text is the reason."""


@dataclass(frozen=True, order=True)
class Cell:
    row: int
    column: int

    def __str__(self) -> str:
        return f"{chr(64 + self.column)}{self.row}"


def cell(text: str) -> Cell:
    column, row = text[:1], text[1:]
    if not "A" <= column <= "Z" or not 1 <= len(row) <= 2 or any(c not in "0123456789" for c in row) or row[0] == "0":
        raise Refused("cell")
    return Cell(int(row), ord(column) - 64)


def area(a: Cell, b: Cell) -> list[Cell]:
    """All cells between two corners."""
    return [Cell(r, c) for r in range(min(a.row, b.row), max(a.row, b.row) + 1) for c in range(min(a.column, b.column), max(a.column, b.column) + 1)]
