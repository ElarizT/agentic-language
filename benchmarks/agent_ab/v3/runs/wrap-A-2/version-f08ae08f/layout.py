"""Puts blocks on the page."""
from blocks import Block


def words(b: Block) -> list[str]:
    return [w for line in b.lines for w in line.split(" ") if w]


def fill(words: list[str], width: int, first: str = "", rest: str = "") -> list[str]:
    """Lines with as many words as there is room for. `first` stands before the first line, and `rest` before the others.
    A word that begins a line and is longer than the room left on it is cut, so that it fills the line; its last piece
    is followed by the words after it."""
    out, line, empty = [], first, True
    for w in words:
        if not empty and len(line) + 1 + len(w) > width:
            out.append(line)
            line, empty = rest, True
        if empty:
            while len(w) > width - len(line):
                cut = width - len(line)
                out.append(line + w[:cut])
                w = w[cut:]
                line = rest
            line += w
        else:
            line += " " + w
        empty = False
    return [*out, line]


def title(b: Block) -> list[str]:
    """In capital letters, and underlined."""
    lines = fill([w.upper() for w in words(b)], b.width)
    return [*lines, "=" * max(map(len, lines))]


class _List:
    """A list on the page: its items are at one level, and it is numbered or not."""

    def __init__(self, numeric: bool, last: int = 0) -> None:
        self.numeric = numeric
        self.last = last
        self.members: list[int] = []


def labels(blocks: list[Block]) -> list[str]:
    """The mark that each item shows on the page, as wide as the widest mark of its list; "" for the other blocks."""
    texts = [""] * len(blocks)
    lists: list[_List] = []
    open_: dict[int, _List] = {}                # by level: the list that is still open there
    for i, b in enumerate(blocks):
        if b.kind != "item":
            open_.clear()
            continue
        for level in [lv for lv in open_ if lv > b.level]:
            del open_[level]
        cur = open_.get(b.level)
        if b.mark == "-":
            new = _List(False)
            texts[i] = "-"
        elif cur is not None and cur.numeric:
            cur.last += 1
            texts[i] = f"{cur.last}."
            new = cur
        else:
            number = int(b.mark[:-1])
            new = _List(True, number)
            texts[i] = f"{number}."
        if new is not cur:
            lists.append(new)
            open_[b.level] = new
        new.members.append(i)
    for lst in lists:
        width = max(len(texts[i]) for i in lst.members)
        for i in lst.members:
            texts[i] = texts[i].rjust(width)
    return texts


def item(b: Block, mark: str = "") -> list[str]:
    space = "  " * b.level
    mark = mark or f"{b.mark} "
    return fill(words(b), b.width, f"{space}{mark} ", space + " " * (len(mark) + 1))


def paragraphs(b: Block) -> list[list[str]]:
    """The words of each paragraph of a quote: a line with no words ends one."""
    out: list[list[str]] = []
    for line in b.lines:
        ws = [w for w in line.split(" ") if w]
        if not ws:
            out.append([]) if out and out[-1] else None
        elif out and out[-1] is not None and (not out or out[-1] is not None):
            pass
    return out


def quote(b: Block) -> list[str]:
    """The paragraphs of the quote, with a line `>` between two of them. Lines with nothing after `>` end a paragraph."""
    paras: list[list[str]] = []
    current: list[str] = []
    for line in b.lines:
        ws = [w for w in line.split(" ") if w]
        if ws:
            current += ws
        elif current:
            paras.append(current)
            current = []
    if current:
        paras.append(current)
    out: list[str] = []
    for para in paras:
        if out:
            out.append(">")
        out += fill(para, b.width, "> ", "> ")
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
    out: list[str] = []
    marks = labels(blocks)
    prev: Block | None = None
    for b, mark in zip(blocks, marks):
        rows = lines(b, mark)
        if b.kind == "quote" and not rows:
            continue                            # a quote without any paragraph has nothing to show
        if prev is not None and not b.kind == prev.kind == "item":
            out.append("")
        out += rows
        prev = b
    return out
