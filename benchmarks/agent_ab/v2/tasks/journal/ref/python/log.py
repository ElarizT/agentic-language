"""The file: the lines of a batch, then `commit N`, where N is the number of these lines."""
import os

from change import Change, Refused, parse, text

FILE = "data.log"


def read(content: bytes) -> tuple[list[list[Change]], int]:
    """The complete batches in a file, and how many bytes they take."""
    out: list[list[Change]] = []
    batch: list[Change] = []
    good = at = 0
    for raw in content.split(b"\n")[:-1]:
        at += len(raw) + 1
        try:
            line = raw.decode("utf-8")
            if not line.startswith("commit "):
                batch.append(parse(line))
                continue
        except (Refused, UnicodeDecodeError):
            raise Refused("damaged")
        if not batch or line != f"commit {len(batch)}":
            raise Refused("damaged")
        out.append(batch)
        batch, good = [], at
    return out, good


def load() -> tuple[list[list[Change]], int | None]:
    """The batches, and where to cut the file off if it ends with an incomplete one."""
    if not os.path.exists(FILE):
        return [], None
    with open(FILE, "rb") as f:
        content = f.read()
    batches, good = read(content)
    return batches, good if good < len(content) else None


def write_batch(batch: list[Change]) -> None:
    with open(FILE, "a", encoding="utf-8", newline="\n") as f:
        f.write("".join(text(c) + "\n" for c in batch) + f"commit {len(batch)}\n")
