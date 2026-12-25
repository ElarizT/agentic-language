"""The file: the lines of a batch, then `commit N`, where N is the number of these lines."""
import os

from change import Change, Refused, parse, text

FILE = "data.log"


def read(content: str) -> list[list[Change]]:
    """The batches in the text of a file."""
    lines = content.split("\n")
    if lines.pop() != "":
        raise Refused("damaged")
    out: list[list[Change]] = []
    batch: list[Change] = []
    for line in lines:
        if line.startswith("commit "):
            if not batch or line != f"commit {len(batch)}":
                raise Refused("damaged")
            out.append(batch)
            batch = []
        else:
            try:
                batch.append(parse(line))
            except Refused:
                raise Refused("damaged")
    if batch:
        raise Refused("damaged")
    return out


def load() -> list[list[Change]]:
    if not os.path.exists(FILE):
        return []
    with open(FILE, encoding="utf-8", newline="\n") as f:
        return read(f.read())


def write_batch(batch: list[Change]) -> None:
    with open(FILE, "a", encoding="utf-8", newline="\n") as f:
        f.write("".join(text(c) + "\n" for c in batch) + f"commit {len(batch)}\n")
