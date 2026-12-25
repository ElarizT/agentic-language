"""Reads commands from standard input and answers them.

`set KEY VALUE` and `del KEY` are written to the file at once, as a batch of one line. Between
`begin` and `end` they are gathered, and written together or not at all.
"""
import sys

from change import Change, Refused, parse
from log import cut, load, write_batch
from state import apply, rows


def commit(state: dict[str, str], lines: list[str]) -> dict[str, str]:
    """Write a batch to the file and return the state after it."""
    batch = [parse(line) for line in lines]
    new = apply(state, batch)
    if batch:
        write_batch(batch)
    return new


def main() -> None:
    sys.stdin.reconfigure(newline="\n")      # type: ignore[union-attr]
    state: dict[str, str] = {}
    try:
        batches, pending, end, size = load()
        for batch in batches:
            state = apply(state, batch)
        apply(state, pending)               # the complete lines of an unfinished batch must be right
    except Refused:
        print("error: damaged")
        return
    if end < size:                          # an unfinished batch: forget it, as if never begun
        cut(end)
        print(f"recovered {len(batches)}")
    waiting: list[str] | None = None        # the lines of a batch that has not ended
    for line in sys.stdin:
        line = line.rstrip("\n")
        try:
            if waiting is not None and line != "end":
                waiting.append(line)
            elif line == "begin":
                waiting = []
            elif line == "list":
                print("\n".join(rows(state)))
            elif line.startswith("get "):
                key = line[4:]
                print(f"= {state[key]}" if key in state else "none")
            else:
                lines, waiting = [line] if waiting is None else waiting, None
                state = commit(state, lines)
                print("ok")
        except Refused as e:
            print(f"error: {e}")


main()
