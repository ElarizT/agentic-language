"""Appends orders to the files in the folder `orders`: a line `DATE QUANTITY ITEM` for each."""
from order import Order


def store(o: Order) -> None:
    with open(f"orders/{o.customer}.txt", "a", encoding="utf-8", errors="surrogateescape", newline="\n") as f:
        f.write(f"{o.date} {o.quantity} {o.item}\n")
