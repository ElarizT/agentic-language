"""The file: the lines of a batch, then `commit N`, where N is the number of these lines.

A line is complete only with its line end, and a batch only with its complete `commit` line. A
file can end with an incomplete batch: the complete lines of it, and then at most one incomplete
line. That is what a killed program leaves; it is cut off before the program goes on.
"""
import os

from change import Change, Refused, parse, text

FILE = "data.log"


def scan(data: bytes) -> tuple[list[list[Change]], int, list[Change]]:
    """The complete batches in the bytes of a file; the length they end at; and the complete lines
    of an incomplete batch at the end. The length is less than the size of the file if the file ends
    with an incomplete batch. Raises Refused if the file is damaged."""
    out: list[list[Change]] = []
    batch: list[Change] = []
    end = 0                                 # where the last complete batch ends
    pos = 0
    while True:
        nl = data.find(b"\n", pos)
        if nl < 0:                          # an incomplete line: anything can be in it
            break
        try:
            line = data[pos:nl].decode("utf-8")
        except UnicodeDecodeError:
            raise Refused("damaged")
        pos = nl + 1
        if line.startswith("commit "):
            if not batch or line != f"commit {len(batch)}":
                raise Refused("damaged")
            out.append(batch)
            batch = []
            end = pos
        else:
            try:
                batch.append(parse(line))
            except Refused:
                raise Refused("damaged")
    return out, end, batch


def load() -> tuple[list[list[Change]], list[Change], int | None]:
    """The complete batches; the complete lines of an incomplete batch at the end; and the length
    the file has to be cut to, if it ends with an incomplete batch (else none)."""
    if not os.path.exists(FILE):
        return [], [], None
    with open(FILE, "rb") as f:
        data = f.read()
    batches, end, tail = scan(data)
    return batches, tail, end if end < len(data) else None


def cut(length: int) -> None:
    os.truncate(FILE, length)


def write_batch(batch: list[Change]) -> None:
    with open(FILE, "a", encoding="utf-8", newline="\n") as f:
        f.write("".join(text(c) + "\n" for c in batch) + f"commit {len(batch)}\n")
