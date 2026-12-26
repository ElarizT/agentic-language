"""Writes orders to the files in the folder `orders`: a line `DATE QUANTITY ITEM` for each, in date order."""
from fields import Refused
from order import Order


def _write(path: str, lines: list[str]) -> None:
    # surrogateescape: the bytes of the files stay as they are
    with open(path, "w", encoding="utf-8", errors="surrogateescape", newline="\n") as f:
        f.writelines(lines)


def store(o: Order) -> int | None:
    """Stores the order. If the file has the same date and item, the quantity is added to
    that line and the new quantity is returned; otherwise None."""
    path = f"orders/{o.customer}.txt"
    try:
        with open(path, encoding="utf-8", errors="surrogateescape", newline="\n") as f:
            lines = f.readlines()
    except FileNotFoundError:
        lines = []
    for i, line in enumerate(lines):
        body = line.rstrip("\n")
        parts = body.split(" ", 2)
        if (len(parts) == 3 and parts[0] == o.date and parts[2] == o.item
                and parts[1].isascii() and parts[1].isdigit()):
            now = int(parts[1]) + o.quantity
            if now > 999:
                raise Refused("quantity")
            lines[i] = f"{parts[0]} {now} {parts[2]}" + line[len(body):]
            _write(path, lines)
            return now
    pos = len(lines)
    for i, line in enumerate(lines):
        if line.split(" ", 1)[0] > o.date:
            pos = i
            break
    if pos == len(lines) and lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n"
    lines.insert(pos, f"{o.date} {o.quantity} {o.item}\n")
    _write(path, lines)
    return None
