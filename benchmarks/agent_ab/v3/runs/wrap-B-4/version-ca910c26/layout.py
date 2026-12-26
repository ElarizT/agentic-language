"""Puts blocks on the page."""
from blocks import Block


def words(b: Block) -> list[str]:
    return [w for line in b.lines for w in line.split(" ") if w]


def fill(words: list[str], width: int, first: str = "", rest: str = "") -> list[str]:
    """Lines with as many words as there is room for. `first` stands before the first line, and `rest` before the others.
    A word too long for a whole line is cut, each piece filling one line to the end."""
    out, line, empty = [], first, True
    for w in words:
        if not empty and len(line) + 1 + len(w) <= width:
            line, empty = line + " " + w, False
            continue
        if not empty:
            out.append(line)
            line, empty = rest, True
        while len(line) + len(w) > width:
            room = max(width - len(line), 1)
            out.append(line + w[:room])
            w, line = w[room:], rest
        if w:
            line, empty = line + w, False
    return out if empty and out else [*out, line]


def title(b: Block) -> list[str]:
    """In capital letters, and underlined."""
    lines = fill([w.upper() for w in words(b)], b.width)
    return [*lines, "=" * max(map(len, lines))]


def marks(blocks: list[Block]) -> dict[int, str]:
    """The mark of each item: `-`, or a number counted from the first number of its list. The numbers of a list are
    as wide as the widest of them, the shorter ones with spaces before them. A list ends with a block that is not an
    item, with an item less deep, or with a `-` item on its level; deeper items have lists of their own."""
    open_: dict[int, list[int]] = {}      # level -> the numbered list open at that level
    groups: list[list[int]] = []
    out: dict[int, str] = {}
    for i, b in enumerate(blocks):
        if b.kind != "item":
            open_.clear()
            continue
        for level in [lv for lv in open_ if lv > b.level]:
            del open_[level]
        if b.mark == "-":
            open_.pop(b.level, None)
            out[i] = "-"
        else:
            if b.level not in open_:
                open_[b.level] = []
                groups.append(open_[b.level])
            open_[b.level].append(i)
    for group in groups:
        first = int(blocks[group[0]].mark[:-1])
        width = len(str(first + len(group) - 1)) + 1
        for k, i in enumerate(group):
            out[i] = f"{first + k}.".rjust(width)
    return out


def item(b: Block, mark: str) -> list[str]:
    """The first word stands after the mark, the others under it."""
    first = f"{'  ' * b.level}{mark} "
    return fill(words(b), b.width, first, " " * len(first))


def quote(b: Block) -> list[str]:
    """The paragraphs of a quote, each line with `> ` before it; a line `>` stands between two paragraphs."""
    paragraphs: list[list[str]] = [[]]
    for line in b.lines:
        if line.strip(" ") == "":
            if paragraphs[-1]:
                paragraphs.append([])
        else:
            paragraphs[-1] += [w for w in line.split(" ") if w]
    out: list[str] = []
    for paragraph in [p for p in paragraphs if p]:
        if out:
            out.append(">")
        out += fill(paragraph, b.width, "> ", "> ")
    return out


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
    numbers = marks(blocks)
    shown = [(b, lines(b, numbers.get(i, ""))) for i, b in enumerate(blocks)]
    shown = [(b, ls) for b, ls in shown if b.kind != "quote" or ls]
    out: list[str] = []
    for i, (b, ls) in enumerate(shown):
        if i > 0 and not b.kind == shown[i - 1][0].kind == "item":
            out.append("")
        out += ls
    return out
