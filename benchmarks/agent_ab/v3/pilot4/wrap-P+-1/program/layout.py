"""Puts blocks on the page."""
from blocks import Block


def words(b: Block) -> list[str]:
    return [w for line in b.lines for w in line.split(" ") if w]


def fill(words: list[str], width: int, first: str = "", rest: str = "") -> list[str]:
    """Lines with as many words as there is room for. `first` stands before the first line, and `rest` before the others;
    the two are equally long. A word for which a whole line isn't long enough is cut."""
    out, line, empty = [], first, True
    for w in words:
        if not empty and len(line) + 1 + len(w) > width:
            out.append(line)
            line, empty = rest, True
        line += w if empty else " " + w
        empty = False
        while len(line) > width:        # only a word that is too long for a whole line
            out.append(line[:width])
            line = rest + line[width:]
    return [*out, line]


def title(b: Block) -> list[str]:
    """In capital letters, and underlined."""
    lines = fill([w.upper() for w in words(b)], b.width)
    return [*lines, "=" * max(map(len, lines))]


def item(b: Block, mark: str) -> list[str]:
    """The further lines begin under the first word."""
    first = f"{'  ' * b.level}{mark} "
    return fill(words(b), b.width, first, " " * len(first))


def numbers(blocks: list[Block]) -> dict[int, str]:
    """The marks of the numbered items by their place in `blocks`: counted, and as wide as the widest in their list."""
    marks: dict[int, str] = {}
    open_lists: dict[int, list[int]] = {}       # by level: the places of the items

    def close(level: int) -> None:
        """Ends the lists on this level and deeper."""
        for deep in [k for k in open_lists if k >= level]:
            places = open_lists.pop(deep)
            typed = blocks[places[0]].mark
            counted = [typed] + [f"{int(typed[:-1]) + n}." for n in range(1, len(places))]
            widest = max(map(len, counted))
            marks.update((i, mark.rjust(widest)) for i, mark in zip(places, counted))

    for i, b in enumerate(blocks):
        if b.kind != "item":
            close(0)
        elif b.mark == "-":
            close(b.level)
        else:
            close(b.level + 1)
            open_lists.setdefault(b.level, []).append(i)
    close(0)
    return marks


def quote(b: Block) -> list[str]:
    """Lines without words part the paragraphs."""
    paragraphs: list[list[str]] = [[]]
    for w in (line.split(" ") for line in b.lines):
        if any(w):
            paragraphs[-1] += filter(None, w)
        elif paragraphs[-1]:
            paragraphs.append([])
    out: list[str] = []
    for p in [p for p in paragraphs if p] or [[]]:
        if out:
            out.append(">")
        out += fill(p, b.width, "> ", "> ")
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
    out: list[str] = []
    marks = numbers(blocks)
    for i, b in enumerate(blocks):
        if i > 0 and not b.kind == blocks[i - 1].kind == "item":
            out.append("")
        out += lines(b, marks.get(i, b.mark))
    return out
