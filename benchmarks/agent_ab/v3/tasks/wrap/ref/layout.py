"""Puts blocks on the page."""
from blocks import Block


def words(b: Block) -> list[str]:
    return [w for line in b.lines for w in line.split(" ") if w]


def fill(words: list[str], width: int, first: str = "", rest: str = "") -> list[str]:
    """Lines with as many words as there is room for. `first` stands before the first line, and `rest` before the others.
    A word that is longer than a line is cut."""
    out, line, empty = [], first, True
    for w in words:
        if not empty and len(line) + 1 + len(w) > width:
            out.append(line)
            line, empty = rest, True
        while empty and len(line) + len(w) > width:
            room = width - len(line)
            out.append(line + w[:room])
            line, w = rest, w[room:]
        line += w if empty else " " + w
        empty = False
    return [*out, line]


def title(b: Block) -> list[str]:
    """In capital letters, and underlined."""
    lines = fill([w.upper() for w in words(b)], b.width)
    return [*lines, "=" * max(map(len, lines))]


def item(b: Block, mark: str) -> list[str]:
    """The further lines begin under the text."""
    first = f"{'  ' * b.level}{mark} "
    return fill(words(b), b.width, first, " " * len(first))


def marks(blocks: list[Block]) -> dict[int, str]:
    """The marks of the items, by their places among the blocks. Numbers are counted, and in a list all are as wide
    as the widest."""
    out: dict[int, str] = {}
    lists: list[list[int]] = []             # the places of the items of each list of numbers
    current: dict[int, list[int]] = {}      # those lists that can go on, by their levels
    for i, b in enumerate(blocks):
        if b.kind != "item":
            current = {}
            continue
        current = {level: x for level, x in current.items() if level <= b.level}
        if b.mark == "-":
            current.pop(b.level, None)
            out[i] = b.mark
        elif b.level in current:
            current[b.level].append(i)
        else:
            current[b.level] = [i]
            lists.append(current[b.level])
    for places in lists:
        first = int(blocks[places[0]].mark[:-1])
        numbers = [f"{first + k}." for k in range(len(places))]
        out |= {i: n.rjust(len(numbers[-1])) for i, n in zip(places, numbers)}
    return out


def quote(b: Block) -> list[str]:
    """Its paragraphs are parted by lines that are empty but for their mark."""
    paragraphs: list[list[str]] = [[]]
    for line in b.lines:
        if line.strip(" "):
            paragraphs[-1] += [w for w in line.split(" ") if w]
        elif paragraphs[-1]:
            paragraphs.append([])
    if len(paragraphs) > 1 and not paragraphs[-1]:
        paragraphs.pop()
    out: list[str] = []
    for p in paragraphs:
        out += [">"] * bool(out) + fill(p, b.width, "> ", "> ")
    return out


def lines(b: Block, mark: str) -> list[str]:
    if b.kind == "title":
        return title(b)
    if b.kind == "item":
        return item(b, mark)
    if b.kind == "quote":
        return quote(b)
    return b.lines if b.kind == "plain" else fill(words(b), b.width)


def page(blocks: list[Block]) -> list[str]:
    """All blocks with an empty line between them, but none between the items of a list."""
    out, all = [], marks(blocks)
    for i, b in enumerate(blocks):
        if i > 0 and not b.kind == blocks[i - 1].kind == "item":
            out.append("")
        out += lines(b, all.get(i, ""))
    return out
