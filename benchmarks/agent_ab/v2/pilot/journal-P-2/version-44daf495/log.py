"""The file: the lines of a batch, then `commit N`, where N is the number of these lines.

A line is complete only with its line end. A batch is complete only with its complete `commit`
line. After the last complete batch the file can hold complete lines of a batch that was not
finished, and then one incomplete line; both are left over from a program that was killed.
"""
import os

from change import Change, Refused, parse, text

FILE = "data.log"


def read(data: bytes) -> tuple[list[list[Change]], list[Change], int]:
    """The complete batches in the bytes of a file, the complete lines after the last of them,
    and the number of bytes up to the end of the last complete batch. Refuses a wrong complete line."""
    batches: list[list[Change]] = []
    batch: list[Change] = []
    end = 0
    pos = 0
    while (i := data.find(b"\n", pos)) >= 0:
        raw = data[pos:i]
        pos = i + 1
        try:
            line = raw.decode("utf-8")
        except UnicodeDecodeError:
            raise Refused("damaged")
        if line.startswith("commit "):
            if not batch or line != f"commit {len(batch)}":
                raise Refused("damaged")
            batches.append(batch)
            batch = []
            end = pos
        else:
            try:
                batch.append(parse(line))
            except Refused:
                raise Refused("damaged")
    return batches, batch, end


def load() -> tuple[list[list[Change]], list[Change], int, int]:
    """The complete batches, the complete lines after them, the end of the complete part,
    and the size of the file. Nothing is changed."""
    if not os.path.exists(FILE):
        return [], [], 0, 0
    with open(FILE, "rb") as f:
        data = f.read()
    batches, pending, end = read(data)
    return batches, pending, end, len(data)


def cut(size: int) -> None:
    """Cut the file off after its first `size` bytes."""
    os.truncate(FILE, size)


def write_batch(batch: list[Change]) -> None:
    with open(FILE, "a", encoding="utf-8", newline="\n") as f:
        f.write("".join(text(c) + "\n" for c in batch) + f"commit {len(batch)}\n")
