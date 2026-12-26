"""Puts blocks on the page."""
from blocks import Block


def words(b: Block) -> list[str]:
    return [w for line in b.lines for w in line.split(" ") if w]


def fill(words: list[str], width: int, first: str = "", rest: str = "") -> list[str]:
    """Lines with as many words as there is room for. `first` stands before the first line, and `rest` before the others.
    A word that is too long for the room that is left goes on a new line, unless it's the first on a line, and is cut
    there so that it fills the line to the end; what follows goes on after its last piece."""
    out, line, empty = [], first, True
    for w in words:
        if not empty and len(line) + 1 + len(w) > width:
            out.append(line)
            line, empty = rest, True
        if not empty:
            line += " "
        while len(line) + len(w) > width:
            cut = max(1, width - len(line))
            out.append(line + w[:cut])
            w, line = w[cut:], rest
        line += w
        empty = False
    return [*out, line]


def title(b: Block) -> list[str]:
    """In capital letters, and underlined."""
    lines = fill([w.upper() for w in words(b)], b.width)
    return [*lines, "=" * max(map(len, lines))]


def marks(blocks: list[Block]) -> dict[int, str]:
    """The mark of each item, by its place in `blocks`: `-`, or a number. The numbers of a list count on from its
    first item, and are all as wide as the widest of them."""
    result: dict[int, str] = {}
    lists: dict[int, list[tuple[int, int]]] = {}     # level -> the open numbered list there: (place, number)

    def close(levels: list[int]) -> None:
        for lv in levels:
            group = lists.pop(lv)
            width = max(len(str(n)) for _, n in group)
            for i, n in group:
                result[i] = f"{n:>{width}}."

    for i, b in enumerate(blocks):
        if b.kind != "item":
            close(list(lists))
        elif b.mark == "-":
            close([lv for lv in lists if lv >= b.level])
            result[i] = "-"
        else:
            close([lv for lv in lists if lv > b.level])
            if b.level in lists:
                n = lists[b.level][-1][1] + 1
            else:
                lists[b.level] = []
                n = int(b.mark[:-1])
            lists[b.level].append((i, n))
    close(list(lists))
    return result


def item(b: Block, mark: str) -> list[str]:
    space = "  " * b.level
    first = f"{space}{mark} "
    return fill(words(b), b.width, first, " " * len(first))


def quote(b: Block) -> list[str]:
    """Paragraphs of the quote, with a line `>` between two of them."""
    paragraphs: list[list[str]] = [[]]
    for line in b.lines:
        if line.strip(" ") == "":
            if paragraphs[-1]:
                paragraphs.append([])
        else:
            paragraphs[-1].append(line)
    out: list[str] = []
    for k, p in enumerate(q for q in paragraphs if q):
        if k:
            out.append(">")
        out += fill([w for line in p for w in line.split(" ") if w], b.width, "> ", "> ")
    return out or fill([], b.width, "> ", "> ")


def lines(b: Block, mark: str = "") -> list[str]:
    if b.kind == "title":
        return title(b)
    if b.kind == "item":
        return item(b, mark)
    if b.kind == "quote":
        return quote(b)
    return b.lines if b.kind == "plain" else fill(words(b), b.width)


def page(blocks: list[Block]) -> list[str]:
    """All blocks with an empty line between them, but none between the items of a list."""
    out: list[str] = []
    mark = marks(blocks)
    for i, b in enumerate(blocks):
        if i > 0 and not b.kind == blocks[i - 1].kind == "item":
            out.append("")
        out += lines(b, mark.get(i, ""))
    return out
