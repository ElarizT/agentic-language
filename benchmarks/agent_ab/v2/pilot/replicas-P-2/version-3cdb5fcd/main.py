"""Reads edits and questions from standard input and prints the answers."""
import sys

from edit import Edit, Refused, parse
from merge import merge
from view import ask


def main() -> None:
    sys.stdin.reconfigure(newline="\n")      # type: ignore[union-attr]
    lines = [line.rstrip("\n") for line in sys.stdin]
    split = lines.index("---") if "---" in lines else len(lines)
    edits: list[Edit] = []
    out: list[str] = []
    for number, line in enumerate(lines[:split], 1):
        try:
            edits.append(parse(line))
        except Refused as e:
            out.append(f"error: line {number}: {e}")
    doc = {h.key: h for h in merge(edits)}
    for line in lines[split + 1:]:
        try:
            out.extend(ask(doc, line))
        except Refused as e:
            out.append(f"error: {e}")
    if out:
        sys.stdout.write("\n".join(out) + "\n")


main()
