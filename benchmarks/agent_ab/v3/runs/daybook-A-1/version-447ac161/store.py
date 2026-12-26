"""Puts orders into the files in the folder `orders`: a line `DATE QUANTITY ITEM` for each.

A new line goes before the first line with a later date, or to the end if there is none.
If a line has the same date and item, the quantity is added to the first such line.
Returns None for a new line, or the new quantity of the line that was added to."""
from fields import Refused
from order import Order

LIMIT = 999


def store(o: Order) -> int | None:
    path = f"orders/{o.customer}.txt"
    try:
        with open(path, encoding="utf-8", errors="surrogateescape", newline="") as f:
            text = f.read()
    except FileNotFoundError:
        text = ""
    # each row: [content, has a newline after it]
    rows: list[list[object]] = []
    parts = text.split("\n")
    tail = parts.pop()
    rows = [[p, True] for p in parts]
    if tail:
        rows.append([tail, False])

    def fields(content: str) -> tuple[str, str, str]:
        p = content.split(" ", 2)
        p += [""] * (3 - len(p))
        return p[0], p[1], p[2]

    for row in rows:
        date, qty, item = fields(str(row[0]))
        if date == o.date and item == o.item:
            total = int(qty) + o.quantity
            if total > LIMIT:
                raise Refused("quantity")
            row[0] = f"{o.date} {total} {o.item}"
            _write(path, rows)
            return total

    new = [f"{o.date} {o.quantity} {o.item}", True]
    at = len(rows)
    for k, row in enumerate(rows):
        if fields(str(row[0]))[0] > o.date:
            at = k
            break
    if at == len(rows) and rows and not rows[-1][1]:
        rows[-1][1] = True
    rows.insert(at, new)
    _write(path, rows)
    return None


def _write(path: str, rows: list[list[object]]) -> None:
    out = "".join(str(c) + ("\n" if nl else "") for c, nl in rows)
    with open(path, "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
        f.write(out)
