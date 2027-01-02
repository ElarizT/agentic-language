"""Reads commands about tables from standard input and answers each. A table is loaded from a file and gets a name;
most commands make a new table out of another one, and give it a name, too:

    t = load orders
    big = where t price > 100
"""
import sys

import files
from table import Table, group, join, order, pick, total, unique, where
from values import Refused


class Tables:
    def __init__(self) -> None:
        self.all: dict[str, Table] = {}

    def get(self, name: str) -> Table:
        if name not in self.all:
            raise Refused("table")
        return self.all[name]

    def make(self, verb: str, w: list[str]) -> Table:
        if verb == "load" and len(w) == 1:
            return files.load(w[0])
        if verb == "where" and len(w) == 4:
            return where(self.get(w[0]), *w[1:])
        if verb == "order" and (len(w) == 2 or len(w) == 3 and w[2] == "down"):
            return order(self.get(w[0]), w[1], len(w) == 3)
        if verb == "pick" and len(w) >= 2 and len(set(w[1:])) == len(w) - 1:
            return pick(self.get(w[0]), w[1:])
        if verb == "join" and len(w) == 3:
            return join(self.get(w[0]), self.get(w[1]), w[2])
        if verb == "unique" and len(w) == 1:
            return unique(self.get(w[0]))
        if verb == "group" and len(w) == 3:
            return group(self.get(w[0]), w[1], w[2])
        raise Refused("syntax")

    def answer(self, line: str) -> list[str]:
        words = line.split(" ")
        if "" in words:
            raise Refused("syntax")
        if len(words) >= 3 and words[1] == "=":
            t = self.all[words[0]] = self.make(words[2], words[3:])
            return [f"{len(t.rows)} rows"]
        verb, *w = words
        if verb == "print" and len(w) == 1:
            t = self.get(w[0])
            return [" | ".join(r) for r in [t.columns, *t.rows]]
        if verb == "save" and len(w) == 2:
            files.save(self.get(w[0]), w[1])
            return ["ok"]
        if verb == "sum" and len(w) == 2:
            t = self.get(w[0])
            return [str(total(t.rows, t.at(w[1])))]
        if verb == "top" and len(w) == 2:
            t = order(self.get(w[0]), w[1], True)
            # empty values come last: if the first row has one, all rows do
            return [" | ".join(t.rows[0])] if t.rows and t.rows[0][t.at(w[1])] != "" else ["nothing"]
        raise Refused("syntax")


def main() -> None:
    sys.stdin.reconfigure(newline="\n")      # type: ignore[union-attr]
    tables = Tables()
    for line in sys.stdin:
        try:
            for row in tables.answer(line.rstrip("\n")):
                print(row)
        except Refused as e:
            print(f"error: {e}")


main()
