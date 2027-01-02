"""Reads and writes tables as files: a line for each row, with commas between the values, and the names of the columns first."""
import os

from table import Table
from values import Refused


def path(name: str) -> str:
    if not name.replace("-", "").isalnum() or not name.isascii():
        raise Refused("name")
    return f"data/{name}.csv"


def load(name: str) -> Table:
    if not os.path.exists(path(name)):
        raise Refused("file")
    with open(path(name), encoding="utf-8", newline="\n") as f:
        columns, *rows = [line.rstrip("\n").split(",") for line in f]
    if any(len(r) != len(columns) for r in rows):
        raise Refused("rows")
    return Table(columns, rows)


def save(t: Table, name: str) -> None:
    with open(path(name), "w", encoding="utf-8", newline="\n") as f:
        f.writelines(",".join(r) + "\n" for r in [t.columns, *t.rows])
