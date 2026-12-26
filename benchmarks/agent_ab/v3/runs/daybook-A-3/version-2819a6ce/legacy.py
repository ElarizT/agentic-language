"""The versions of `split` and `store` as they were before the change, kept for comparison."""
from fields import Refused
from order import Order


def split_old(line: str) -> list[str]:
    out, i = [], 0
    while True:
        field = ""
        if line[i:i + 1] == '"':
            i += 1
            while True:
                end = line.find('"', i)
                if end < 0:
                    raise Refused("quote")
                field += line[i:end]
                i = end + 1
                if line[i:i + 1] != '"':
                    break
                field += '"'
                i += 1
            if line[i:i + 1] not in ("", ","):
                raise Refused("quote")
        else:
            end = line.find(",", i)
            field = line[i:] if end < 0 else line[i:end]
            if '"' in field:
                raise Refused("quote")
            i += len(field)
        out.append(field)
        if i >= len(line):
            return out
        i += 1


def store_old(o: Order, folder: str = "orders") -> None:
    with open(f"{folder}/{o.customer}.txt", "a", encoding="utf-8", newline="\n") as f:
        f.write(f"{o.date} {o.quantity} {o.item}\n")
