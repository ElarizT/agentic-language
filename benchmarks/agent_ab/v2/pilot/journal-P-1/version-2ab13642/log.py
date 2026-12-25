"""The file: the lines of a batch, then `commit N`, where N is the number of these lines.

A line is complete only with its line end, and a batch only with its complete `commit` line. A file
that ends with an incomplete batch (the program was killed while writing it) is cut back to the end
of its last complete batch when the program starts.
"""
import os

from change import Change, Refused, parse, text
from state import apply

FILE = "data.log"


def read(data: bytes) -> tuple[dict[str, str], int, int]:
    """Scan the bytes of a file. Returns the state after the last complete batch, the number of
    complete batches, and the length of the file up to the end of the last complete batch.
    Raises Refused if the complete lines are wrong; the incomplete last line is not looked at."""
    state: dict[str, str] = {}      # the state after the last complete batch
    working: dict[str, str] = {}    # the state after all the complete lines so far
    count = 0
    end = 0
    pending = 0                     # the complete lines of the batch that has not ended
    pos = 0
    while True:
        nl = data.find(b"\n", pos)
        if nl < 0:
            break
        try:
            line = data[pos:nl].decode("utf-8")
        except UnicodeDecodeError:
            raise Refused("damaged")
        pos = nl + 1
        if line.startswith("commit "):
            if pending == 0 or line != f"commit {pending}":
                raise Refused("damaged")
            state = working
            count += 1
            end = pos
            pending = 0
        else:
            working = apply(working, [parse(line)])
            pending += 1
    return state, count, end


def recover() -> dict[str, str]:
    """The state of the file. An incomplete batch at its end is cut off, and that is reported."""
    if not os.path.exists(FILE):
        return {}
    with open(FILE, "rb") as f:
        data = f.read()
    state, count, end = read(data)
    if end < len(data):
        with open(FILE, "r+b") as f:
            f.truncate(end)
        print(f"recovered {count}")
    return state


def write_batch(batch: list[Change]) -> None:
    with open(FILE, "a", encoding="utf-8", newline="\n") as f:
        f.write("".join(text(c) + "\n" for c in batch) + f"commit {len(batch)}\n")
