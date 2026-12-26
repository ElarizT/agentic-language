"""Writes orders to the files in the folder `orders`: a line `DATE QUANTITY ITEM` for each.

The lines of a file are kept in date order: a new line goes before the first line with a later
date. If a line with the same date and item is there already, its quantity is raised instead."""
from fields import Refused
from order import Order

MAX_QUANTITY = 999


def split_lines(data: bytes) -> list[bytes]:
    """The lines with their `\\n`; only `\\n` ends a line, nothing else is changed."""
    parts = data.split(b"\n")
    lines = [p + b"\n" for p in parts[:-1]]
    if parts[-1]:
        lines.append(parts[-1])
    return lines


def store(o: Order, folder: str = "orders") -> int | None:
    """Stores the order. Returns None for a new line, or the new quantity when it was added to a line."""
    path = f"{folder}/{o.customer}.txt"
    try:
        with open(path, "rb") as f:
            data = f.read()
    except FileNotFoundError:
        data = b""
    lines = split_lines(data)
    decoded = [raw.rstrip(b"\n").decode("utf-8", "surrogateescape") for raw in lines]

    for k, text in enumerate(decoded):
        parts = text.split(" ", 2)
        if len(parts) == 3 and parts[0] == o.date and parts[2] == o.item:
            total = int(parts[1]) + o.quantity
            if total > MAX_QUANTITY:
                raise Refused("quantity")
            end = b"\n" if lines[k].endswith(b"\n") else b""
            lines[k] = f"{o.date} {total} {o.item}".encode("utf-8") + end
            _write(path, lines)
            return total

    new = f"{o.date} {o.quantity} {o.item}\n".encode("utf-8")
    at = len(lines)
    for k, text in enumerate(decoded):
        if text.split(" ", 1)[0] > o.date:
            at = k
            break
    if at == len(lines) and lines and not lines[-1].endswith(b"\n"):
        lines[-1] += b"\n"          # the last line had no end; keep the new line apart from it
    lines.insert(at, new)
    _write(path, lines)
    return None


def _write(path: str, lines: list[bytes]) -> None:
    with open(path, "wb") as f:
        f.write(b"".join(lines))
