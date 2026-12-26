"""Puts orders into the files in the folder `orders`: a line `DATE QUANTITY ITEM` for each."""
from fields import Refused
from order import Order


def _text(record: bytes) -> str:
    return record.rstrip(b"\n").decode("utf-8")


def store(o: Order) -> str:
    """Adds the order to its file and says so. The same date and item add to the first such line."""
    path = f"orders/{o.customer}.txt"
    try:
        with open(path, "rb") as f:
            data = f.read()
    except FileNotFoundError:
        data = b""
    parts = data.split(b"\n")
    records = [p + b"\n" for p in parts[:-1]]
    if parts[-1]:
        records.append(parts[-1])
    for i, rec in enumerate(records):
        date, qty, item = (_text(rec).split(" ", 2) + ["", ""])[:3] if rec.strip() else ("", "", "")
        if date == o.date and item == o.item and qty != "":
            total = int(qty) + o.quantity
            if total > 999:
                raise Refused("quantity")
            records[i] = f"{o.date} {total} {o.item}".encode("utf-8") + (b"\n" if rec.endswith(b"\n") else b"")
            _write(path, records)
            return f"ok, now {total}"
    new = f"{o.date} {o.quantity} {o.item}\n".encode("utf-8")
    at = len(records)
    for i, rec in enumerate(records):
        if _text(rec).split(" ", 2)[0] > o.date:
            at = i
            break
    if at == len(records) and records and not records[-1].endswith(b"\n"):
        records[-1] += b"\n"
    records.insert(at, new)
    _write(path, records)
    return "ok"


def _write(path: str, records: list[bytes]) -> None:
    with open(path, "wb") as f:
        f.write(b"".join(records))
