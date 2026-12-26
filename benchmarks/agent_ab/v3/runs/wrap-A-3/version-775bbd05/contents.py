"""What is in a text: the answer to `.contents`, `.count` and `.links` at its end."""
import re

from blocks import Block
from layout import words

ORDERS = (".contents", ".count", ".links")


def contents(blocks: list[Block]) -> list[str]:
    """The titles, and how many words follow each of them."""
    out: list[tuple[str, int]] = []
    for b in blocks:
        if b.kind == "title":
            out.append((" ".join(words(b)), 0))
        elif out and b.kind != "plain":
            out[-1] = out[-1][0], out[-1][1] + len(words(b))
    return [f"{name}: {n} words" for name, n in out] or ["no titles"]


def count(blocks: list[Block]) -> list[str]:
    """How many blocks there are of each kind."""
    kinds = [b.kind for b in blocks]
    return [", ".join(f"{kinds.count(k)} {k}" for k in dict.fromkeys(kinds)) or "nothing"]


def links(blocks: list[Block]) -> list[str]:
    """The addresses in the text, each one once."""
    found = [w.rstrip(".,;:!?)") for b in blocks if b.kind != "plain" for w in words(b) if re.match(r"\(?https?://", w)]
    return list(dict.fromkeys(w.lstrip("(") for w in found)) or ["no links"]


def answer(order: str, blocks: list[Block]) -> list[str]:
    return {".contents": contents, ".count": count, ".links": links}[order](blocks)
