"""Stores orders in the files in the folder `orders`: a line `DATE QUANTITY ITEM` for each.

An order whose date and item are both on a line of the file adds its quantity to the first such
line; otherwise its line goes before the first line with a later date, or to the end."""
from fields import Refused
from order import Order

ENC = {"encoding": "utf-8", "errors": "surrogateescape", "newline": "\n"}


def store(o: Order) -> int | None:
    """Returns the new quantity when it was added to a line, else None."""
    path = f"orders/{o.customer}.txt"
    try:
        with open(path, "r", **ENC) as f:  # type: ignore[call-overload]
            text = f.read()
    except FileNotFoundError:
        text = ""
    parts = text.split("\n")
    ends_nl = parts[-1] == ""
    lines = parts[:-1] if ends_nl else parts

    for idx, ln in enumerate(lines):
        fields = ln.split(" ", 2)
        if len(fields) == 3 and fields[0] == o.date and fields[2] == o.item:
            new = int(fields[1]) + o.quantity
            if new > 999:
                raise Refused("quantity")
            lines[idx] = f"{o.date} {new} {o.item}"
            _write(path, lines, ends_nl)
            return new

    line = f"{o.date} {o.quantity} {o.item}"
    at = len(lines)
    for idx, ln in enumerate(lines):
        if ln.split(" ", 1)[0] > o.date:
            at = idx
            break
    lines.insert(at, line)
    _write(path, lines, ends_nl or at == len(lines) - 1)
    return None


def _write(path: str, lines: list[str], ends_nl: bool) -> None:
    with open(path, "w", **ENC) as f:  # type: ignore[call-overload]
        f.write("\n".join(lines) + ("\n" if ends_nl else ""))
