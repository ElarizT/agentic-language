"""Stores orders in the files in the folder `orders`, one line `DATE QUANTITY ITEM` each,
in date order. An order for the same date and item as a line already there adds to that line."""
from fields import Refused
from order import Order

LIMIT = 999


def store(o: Order) -> int | None:
    """Stores the order. Returns the new quantity if it was added to a line, else None."""
    path = f"orders/{o.customer}.txt"
    try:
        with open(path, encoding="utf-8", newline="") as f:
            text = f.read()
    except FileNotFoundError:
        text = ""
    # each line as [content, has a newline after it]
    lines: list[list] = []
    if text:
        parts = text.split("\n")
        if text.endswith("\n"):
            parts.pop()
        for k, p in enumerate(parts):
            lines.append([p, k < len(parts) - 1 or text.endswith("\n")])

    def fields(content: str) -> tuple[str, str, str]:
        p = content.split(" ", 2)
        return (p[0], p[1], p[2]) if len(p) == 3 else ("", "", "")

    for entry in lines:
        date, qty, item = fields(entry[0])
        if date == o.date and item == o.item:
            new = int(qty) + o.quantity
            if new > LIMIT:
                raise Refused("quantity")
            entry[0] = f"{date} {new} {item}"
            _write(path, lines)
            return new

    new_line = [f"{o.date} {o.quantity} {o.item}", True]
    at = len(lines)
    for k, entry in enumerate(lines):
        if fields(entry[0])[0] > o.date:
            at = k
            break
    if at == len(lines) and lines:
        lines[-1][1] = True
    lines.insert(at, new_line)
    _write(path, lines)
    return None


def _write(path: str, lines: list[list]) -> None:
    text = "".join(c + ("\n" if nl else "") for c, nl in lines)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)
