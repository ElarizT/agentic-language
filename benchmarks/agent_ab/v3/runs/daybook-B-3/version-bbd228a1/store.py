"""Stores orders in the files in the folder `orders`, one line `DATE QUANTITY ITEM` each.

A new line goes before the first line with a later date, else at the end. An order with the
same date and item as a line is added to the first such line instead."""
from fields import Refused
from order import Order


def parse(line: str) -> tuple[str, str, str] | None:
    """The date, quantity and item of a line, or None if it has no such parts."""
    parts = line.split(" ", 2)
    return (parts[0], parts[1], parts[2]) if len(parts) == 3 else None


def save(path: str, lines: list[str], terminated: bool) -> None:
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write("\n".join(lines) + ("\n" if terminated else ""))


def store(o: Order) -> int | None:
    """Stores the order. Returns the new quantity if it was added to a line, else None."""
    path = f"orders/{o.customer}.txt"
    try:
        with open(path, encoding="utf-8", newline="") as f:
            text = f.read()
    except FileNotFoundError:
        text = ""
    lines = text.split("\n")
    if lines[-1] == "":
        lines.pop()
    terminated = text == "" or text.endswith("\n")
    for i, line in enumerate(lines):
        p = parse(line)
        if p and p[0] == o.date and p[2] == o.item:
            quantity = int(p[1]) + o.quantity
            if quantity > 999:
                raise Refused("quantity")
            lines[i] = f"{o.date} {quantity} {o.item}"
            save(path, lines, terminated)
            return quantity
    at = next((i for i, line in enumerate(lines) if (p := parse(line)) and p[0] > o.date), len(lines))
    lines.insert(at, f"{o.date} {o.quantity} {o.item}")
    save(path, lines, terminated or at == len(lines) - 1)
    return None
