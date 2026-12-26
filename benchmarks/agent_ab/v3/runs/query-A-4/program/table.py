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
    return Table(t.columns, [r for r in t.rows if holds(r[i], operator, value) and r[i] != ""])


def order(t: Table, column: str, down: bool) -> Table:
    """Sorted by a column. Rows with the same value stay in their order; rows with an empty value come last."""
    i = t.at(column)
    known = [r for r in t.rows if r[i] != ""]
    unknown = [r for r in t.rows if r[i] == ""]
    rows = sorted(known, key=lambda r: key(r[i]), reverse=down)
    return Table(t.columns, rows + unknown)


def top(t: Table, column: str) -> Row | None:
    """The first row of the order by a column, going down, that has a value there; None if there is none."""
    i = t.at(column)
    for r in order(t, column, True).rows:
        if r[i] != "":
            return r
    return None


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
    rows: list[Row] = []
    for r in a.rows:
        matches = [s for s in b.rows if holds(r[i], "=", s[j]) and r[i] != ""]
        if matches:
            rows += [r + [s[k] for k in rest] for s in matches]
        else:
            rows.append(r + [""] * len(rest))
    return Table(a.columns + [b.columns[k] for k in rest], rows)


def unique(t: Table) -> Table:
    """Rows that are there more than once stay only in the first place."""
    return Table(t.columns, [list(r) for r in dict.fromkeys(tuple(r) for r in t.rows)])


def total(rows: list[Row], i: int) -> int:
    """The sum of a column; empty values are left out."""
    known = [r[i] for r in rows if r[i] != ""]
    if not all(is_number(v) for v in known):
        raise Refused("number")
    return sum(int(v) for v in known)


def group(t: Table, by: str, column: str) -> Table:
    """For each value of a column how many rows have it, and the sum of another column in them; sorted by the value."""
    i, j = t.at(by), t.at(column)
    groups: dict[tuple[int, int, str], list[Row]] = {}
    unknown: list[Row] = []
    for r in t.rows:
        if r[i] == "":
            unknown.append(r)
        else:
            groups.setdefault(key(r[i]), []).append(r)
    ordered = [rows for _, rows in sorted(groups.items())] + ([unknown] if unknown else [])
    return Table([by, "rows", "sum"], [[rows[0][i], str(len(rows)), str(total(rows, j))] for rows in ordered])
