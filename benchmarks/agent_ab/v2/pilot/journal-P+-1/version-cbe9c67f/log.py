"""The file: the lines of a batch, then `commit N`, where N is the number of these lines.

A line is complete only with its line end, and a batch only with its complete `commit` line.
The file may end in an incomplete batch: complete lines that are not yet committed, then one
line that is cut off. Such a batch is cut off before the program goes on.
"""
import os

from change import Change, Refused, parse, text

FILE = "data.log"


def read(data: bytes) -> tuple[list[list[Change]], int, list[Change]]:
    """The complete batches in the bytes of a file, the length of the text they take, and the
    complete lines after them that are not yet a batch. Raises Refused if the file is damaged."""
    out: list[list[Change]] = []
    batch: list[Change] = []
    end = 0                                  # the end of the last complete batch
    pos = 0
    while (nl := data.find(b"\n", pos)) >= 0:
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
    # what is left after pos is a line that is cut off: it can be anything
    return out, end, batch


def load() -> tuple[list[list[Change]], list[Change], int | None]:
    """The complete batches in the file, the complete lines of an incomplete batch after them
    (empty if there is none), and the length the file must be cut to if it ends in an
    incomplete batch (None if it doesn't)."""
    if not os.path.exists(FILE):
        return [], [], None
    with open(FILE, "rb") as f:
        data = f.read()
    batches, end, pending = read(data)
    if end == len(data):
        return batches, [], None
    return batches, pending, end


def cut(size: int) -> None:
    """Cut the file off at this length."""
    with open(FILE, "r+b") as f:
        f.truncate(size)
        f.flush()
        os.fsync(f.fileno())


def write_batch(batch: list[Change]) -> None:
    with open(FILE, "a", encoding="utf-8", newline="\n") as f:
        f.write("".join(text(c) + "\n" for c in batch) + f"commit {len(batch)}\n")
