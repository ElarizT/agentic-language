"""Keeps the orders in files in the folder `orders`: a line `DATE QUANTITY ITEM` for each."""
import os

from fields import Refused
from order import Order


def store(o: Order) -> int | None:
    """A new line stands before those with a later date. If there is a line with this date and item already, the
    quantity is added to it: then it returns the new one."""
    path = f"orders/{o.customer}.txt"
    lines: list[str] = []
    if os.path.exists(path):
        with open(path, encoding="utf-8", newline="\n") as f:
            lines = f.readlines()
    now, new = None, f"{o.date} {o.quantity} {o.item}\n"
    for i, line in enumerate(lines):
        date, quantity, item = line.rstrip("\n").split(" ", 2)
        if (date, item) == (o.date, o.item):
            now = int(quantity) + o.quantity
            if now > 999:
                raise Refused("quantity")
            lines[i] = f"{date} {now} {item}\n"
            break
    else:
        lines.insert(next((i for i, line in enumerate(lines) if line[:10] > o.date), len(lines)), new)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.writelines(lines)
    return now
