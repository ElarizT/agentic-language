"""Puts blocks on the page."""
from blocks import Block


def words(b: Block) -> list[str]:
    return [w for line in b.lines for w in line.split(" ") if w]


def fill(words: list[str], width: int, first: str = "", rest: str = "") -> list[str]:
    """Lines with as many words as there is room for. `first` stands before the first line, and `rest` before the others. A word that is too long for a line is cut, and the rest of it goes on in the next."""
    out, line, empty = [], first, True
    for w in words:
        if not empty and len(line) + 1 + len(w) > width:
            out.append(line)
            line, empty = rest, True
        if not empty:
            line += " "
        while len(line) + len(w) > width:
            cut = width - len(line)
            out.append(line + w[:cut])
            w = w[cut:]
            line, empty = rest, True
        line += w
        empty = False
    return [*out, line]


def title(b: Block) -> list[str]:
    """In capital letters, and underlined."""
    lines = fill([w.upper() for w in words(b)], b.width)
    return [*lines, "=" * max(map(len, lines))]


def item(b: Block, mark: str) -> list[str]:
    """The mark comes first; the other lines begin under the first word of the item."""
    first = f"{'  ' * b.level}{mark} "
    return fill(words(b), b.width, first, " " * len(first))


def quote(b: Block) -> list[str]:
    """Paragraphs, which a line with nothing after `>` ends; a line `>` stands between two of them."""
    paras: list[list[str]] = []
    cur: list[str] = []
    for line in b.lines:
        if line.strip(" "):
            cur.append(line)
        elif cur:
            paras.append(cur)
            cur = []
    if cur:
        paras.append(cur)
    out: list[str] = []
    for i, p in enumerate(paras or [[]]):
        if i > 0:
            out.append(">")
        out += fill([w for line in p for w in line.split(" ") if w], b.width, "> ", "> ")
    return out


def lines(b: Block, mark: str = "") -> list[str]:
    if b.kind == "title":
        return title(b)
    if b.kind == "item":
        return item(b, mark)
    if b.kind == "quote":
        return quote(b)
    return b.lines if b.kind == "plain" else fill(words(b), b.width)


def marks(blocks: list[Block]) -> dict[int, str]:
    """The mark of each item: `-`, or its number. A list counts on from its first number, and all its numbers are as wide as the widest."""
    groups: list[list[int]] = []        # the items of each list
    opened: dict[int, list[int]] = {}   # per level, the list that is still open
    out: dict[int, str] = {}
    for i, b in enumerate(blocks):
        if b.kind != "item":
            opened = {}
            continue
        for level in [lv for lv in opened if lv > b.level]:
            del opened[level]
        if b.mark == "-":
            opened.pop(b.level, None)
            out[i] = "-"
        else:
            if b.level not in opened:
                opened[b.level] = []
                groups.append(opened[b.level])
            opened[b.level].append(i)
    for group in groups:
        first = int(blocks[group[0]].mark[:-1])
        texts = [f"{first + k}." for k in range(len(group))]
        width = max(map(len, texts))
        for i, t in zip(group, texts):
            out[i] = t.rjust(width)
    return out


def page(blocks: list[Block]) -> list[str]:
    """All blocks with an empty line between them, but none between the items of a list."""
    mark = marks(blocks)
    out: list[str] = []
    for i, b in enumerate(blocks):
        if i > 0 and not b.kind == blocks[i - 1].kind == "item":
            out.append("")
        out += lines(b, mark.get(i, ""))
    return out
