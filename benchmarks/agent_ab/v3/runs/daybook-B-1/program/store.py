"""Puts the orders in the files in the folder `orders`: a line `DATE QUANTITY ITEM` for each, in date order."""
from fields import Refused
from order import Order


def day(line: str) -> str:
    """The date a line starts with, if it is a date `YYYY-MM-DD`; else nothing."""
    d = line.partition(" ")[0]
    return d if len(d) == 10 and d[4] == d[7] == "-" and d.replace("-", "").isdigit() else ""


def store(o: Order) -> int | None:
    """Stores the order. Returns None for a new line, else the new quantity of the line it was added to."""
    path = f"orders/{o.customer}.txt"
    try:
        with open(path, encoding="utf-8", errors="surrogateescape", newline="") as f:
            text = f.read()
    except FileNotFoundError:
        text = ""
    sealed = text == "" or text.endswith("\n")
    lines = text.split("\n")
    if lines[-1] == "":
        lines.pop()
    last = None if sealed else lines[-1]
    now = None
    for n, line in enumerate(lines):
        date = day(line)
        qty, _, item = line[11:].partition(" ")
        if date == o.date and item == o.item:
            now = int(qty) + o.quantity
            if now > 999:
                raise Refused("quantity")
            lines[n] = f"{date} {now} {item}"
            break
    else:
        at = next((n for n, line in enumerate(lines) if day(line) > o.date), len(lines))
        lines.insert(at, f"{o.date} {o.quantity} {o.item}")
    out = "\n".join(lines)
    if sealed or lines[-1] != last:
        out += "\n"
    with open(path, "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
        f.write(out)
    return now
