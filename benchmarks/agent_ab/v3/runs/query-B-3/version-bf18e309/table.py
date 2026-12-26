"""Tables, and what can be made of them. Nothing here changes a table: the result is always a new one."""
from dataclasses import dataclass

from values import Refused, holds, is_number, key

Row = list[str]


@dataclass(frozen=True)
class Table:
    columns: list[str]
    rows: list[Row]

    def at(self, column: str) -> int:
        """The place of a column."""
        if column not in self.columns:
            raise Refused("column")
        return self.columns.index(column)


def where(t: Table, column: str, operator: str, value: str) -> Table:
    """The rows for which a condition holds."""
    i = t.at(column)
    return Table(t.columns, [r for r in t.rows if holds(r[i], operator, value)])


def order(t: Table, column: str, down: bool) -> Table:
    """Sorted by a column. Rows with the same value stay in their order."""
    i = t.at(column)
    rows = sorted(t.rows, key=lambda r: key(r[i]))
    return Table(t.columns, rows[::-1] if down else rows)


def pick(t: Table, columns: list[str]) -> Table:
    """Only some columns, in this order."""
    places = [t.at(c) for c in columns]
    return Table(columns, [[r[i] for i in places] for r in t.rows])


def join(a: Table, b: Table, column: str) -> Table:
    """Each row of a with each row of b that has the same value in a column that both have."""
    i, j = a.at(column), b.at(column)
    rest = [k for k in range(len(b.columns)) if k != j]
    if any(b.columns[k] in a.columns for k in rest):
        raise Refused("twice")
    rows = [r + [s[k] for k in rest] for r in a.rows for s in b.rows if holds(r[i], "=", s[j])]
    return Table(a.columns + [b.columns[k] for k in rest], rows)


def unique(t: Table) -> Table:
    """Rows that are there more than once stay only in the first place."""
    return Table(t.columns, [list(r) for r in dict.fromkeys(tuple(r) for r in t.rows)])


def total(rows: list[Row], i: int) -> int:
    if not all(is_number(r[i]) for r in rows):
        raise Refused("number")
    return sum(int(r[i]) for r in rows)


def group(t: Table, by: str, column: str) -> Table:
    """For each value of a column how many rows have it, and the sum of another column in them; sorted by the value."""
    i, j = t.at(by), t.at(column)
    groups: dict[tuple[int, int, str], list[Row]] = {}
    for r in t.rows:
        groups.setdefault(key(r[i]), []).append(r)
    return Table([by, "rows", "sum"], [[rows[0][i], str(len(rows)), str(total(rows, j))] for _, rows in sorted(groups.items())])
