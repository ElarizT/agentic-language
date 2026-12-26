"""Reads commands for a sheet of cells from standard input and answers each."""
import sys

from names import Refused, cell
from sheet import Sheet, shown

# How many words follow each verb. The last one of `set` is the rest of the line.
WORDS = {"set": 2, "clear": 1, "copy": 2, "get": 1, "text": 1, "show": 0, "users": 1}


def answer(sheet: Sheet, line: str) -> list[str]:
    verb, *words = line.split(" ", 2 if line.startswith("set ") else -1)
    if verb not in WORDS:
        raise Refused("unknown")
    if len(words) != WORDS[verb] or "" in words:
        raise Refused("syntax")
    if verb == "set":
        sheet.set(cell(words[0]), words[1])
    elif verb == "clear":
        sheet.clear(cell(words[0]))
    elif verb == "copy":
        sheet.copy(cell(words[0]), cell(words[1]))
    elif verb == "get":
        return [shown(sheet.value(cell(words[0])))]
    elif verb == "text":
        return [sheet.texts.get(cell(words[0]), "nothing")]
    elif verb == "users":
        return [" ".join(map(str, sheet.users(cell(words[0])))) or "none"]
    else:
        return [f"{c} {shown(sheet.value(c))}" for c in sorted(sheet.texts)] or ["nothing"]
    return ["ok"]


def main() -> None:
    sys.stdin.reconfigure(newline="\n")      # type: ignore[union-attr]
    sheet = Sheet()
    for line in sys.stdin:
        try:
            for row in answer(sheet, line.rstrip("\n")):
                print(row)
        except Refused as e:
            print(f"error: {e}")


main()
