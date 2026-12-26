"""Puts blocks on the page."""
from blocks import Block


def words(b: Block) -> list[str]:
    return [w for line in b.lines for w in line.split(" ") if w]


def fill(words: list[str], width: int, first: str = "", rest: str = "") -> list[str]:
    """Lines with as many words as there is room for. `first` stands before the first line, and `rest` before the others.
    A word that is too long for a whole line is cut, and fills the line to the end."""
    out, line, empty = [], first, True
    for w in words:
        if not empty and len(line) + 1 + len(w) > width:
            out.append(line)
            line, empty = rest, True
        while len(w) > width - len(line) - (0 if empty else 1):
            room = width - len(line)
            out.append(line + w[:room])
            w, line, empty = w[room:], rest, True
        line += w if empty else " " + w
        empty = False
    return [*out, line]


def title(b: Block) -> list[str]:
    """In capital letters, and underlined."""
    lines = fill([w.upper() for w in words(b)], b.width)
    return [*lines, "=" * max(map(len, lines))]


def item(b: Block) -> list[str]:
    """The second and further lines begin under the first word."""
    first = f"{'  ' * b.level}{b.mark} "
    return fill(words(b), b.width, first, " " * len(first))


def quote(b: Block) -> list[str]:
    """Paragraphs, with a line `>` between two of them. A line with nothing after `>` ends a paragraph."""
    paragraphs: list[list[str]] = [[]]
    for line in b.lines:
        if line.strip():
            paragraphs[-1].append(line)
        elif paragraphs[-1]:
            paragraphs.append([])
    out: list[str] = []
    for p in paragraphs:
        if p:
            if out:
                out.append(">")
            out += fill([w for line in p for w in line.split(" ") if w], b.width, "> ", "> ")
    return out or fill([], b.width, "> ", "> ")


def lines(b: Block) -> list[str]:
    if b.kind == "title":
        return title(b)
    if b.kind == "item":
        return item(b)
    if b.kind == "quote":
        return quote(b)
    return b.lines if b.kind == "plain" else fill(words(b), b.width)


def page(blocks: list[Block]) -> list[str]:
    """All blocks with an empty line between them, but none between the items of a list."""
    out: list[str] = []
    for i, b in enumerate(blocks):
        if i > 0 and not b.kind == blocks[i - 1].kind == "item":
            out.append("")
        out += lines(b)
    return out
