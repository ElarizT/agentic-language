"""Puts blocks on the page."""
from blocks import Block


def words(b: Block) -> list[str]:
    return word_list(b.lines)


def word_list(lines: list[str]) -> list[str]:
    return [w for line in lines for w in line.split(" ") if w]


def fill(words: list[str], width: int, first: str = "", rest: str = "") -> list[str]:
    """Lines with as many words as there is room for. `first` stands before the first line, and `rest` before the others.
    A word that is not long enough for a whole line starts on a new line (unless it is first), and is cut to fill the lines."""
    out, line, empty = [], first, True
    for w in words:
        room = width - len(line) - (0 if empty else 1)
        if len(w) > room and not empty:
            out.append(line)
            line, empty = rest, True
            room = width - len(line)
        while len(w) > room:
            cut = max(room, 1)
            out.append(line + w[:cut])
            w = w[cut:]
            line, empty = rest, True
            room = max(width - len(rest), 1)
        line += w if empty else " " + w
        empty = False
    return [*out, line]


def title(b: Block) -> list[str]:
    """In capital letters, and underlined."""
    lines = fill([w.upper() for w in words(b)], b.width)
    return [*lines, "=" * max(map(len, lines))]


def item(b: Block, mark: str) -> list[str]:
    space = "  " * b.level
    return fill(words(b), b.width, f"{space}{mark} ", space + " " * (len(mark) + 1))


def quote(b: Block) -> list[str]:
    """Paragraphs of the quote, with a line `>` between two of them."""
    paras: list[list[str]] = [[]]
    for line in b.lines:
        if line.strip():
            paras[-1].append(line)
        elif paras[-1]:
            paras.append([])
    paras = [p for p in paras if p]
    if not paras:
        return fill([], b.width, "> ", "> ")
    out: list[str] = []
    for i, p in enumerate(paras):
        if i:
            out.append(">")
        out += fill(word_list(p), b.width, "> ", "> ")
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
    """The mark of each item. The numbers of a list count on from the first one typed, and are all as wide as the widest."""
    counted: dict[int, tuple[int, int]] = {}    # item -> (number, list)
    active: dict[int, tuple[int, int]] = {}     # level -> (next number, list), for the open numbered lists
    lists = 0
    for i, b in enumerate(blocks):
        if b.kind != "item":
            active = {}
            continue
        active = {lev: v for lev, v in active.items() if lev <= b.level}
        if b.mark == "-":
            active.pop(b.level, None)
            continue
        if b.level in active:
            n, lst = active[b.level]
        else:
            n, lst = int(b.mark[:-1]), lists
            lists += 1
        counted[i] = (n, lst)
        active[b.level] = (n + 1, lst)
    width: dict[int, int] = {}
    for n, lst in counted.values():
        width[lst] = max(width.get(lst, 0), len(str(n)))
    out: dict[int, str] = {}
    for i, b in enumerate(blocks):
        if b.kind == "item":
            out[i] = f"{counted[i][0]:>{width[counted[i][1]]}}." if i in counted else b.mark
    return out


def page(blocks: list[Block]) -> list[str]:
    """All blocks with an empty line between them, but none between the items of a list."""
    out: list[str] = []
    marked = marks(blocks)
    for i, b in enumerate(blocks):
        if i > 0 and not b.kind == blocks[i - 1].kind == "item":
            out.append("")
        out += lines(b, marked.get(i, ""))
    return out
