"""Puts blocks on the page."""
from dataclasses import dataclass, field

from blocks import Block


def words(b: Block) -> list[str]:
    return [w for line in b.lines for w in line.split(" ") if w]


def fill(words: list[str], width: int, first: str = "", rest: str = "") -> list[str]:
    """Lines with as many words as there is room for. `first` stands before the first line, and `rest` before the others.
    A word that is not long enough for a whole line begins on a new line, or right after `first`, and is cut so that
    it fills each line to the end; what follows goes on after its last piece."""
    out, line, empty = [], first, True
    for w in words:
        if not empty and len(line) + 1 + len(w) <= width:
            line += " " + w
            continue
        if not empty:
            out.append(line)
            line = rest
        while len(line) + len(w) > width:
            k = width - len(line)
            out.append(line + w[:k])
            line, w = rest, w[k:]
        line += w
        empty = False
    return [*out, line]


def title(b: Block) -> list[str]:
    """In capital letters, and underlined."""
    lines = fill([w.upper() for w in words(b)], b.width)
    return [*lines, "=" * max(map(len, lines))]


def item(b: Block, mark: str) -> list[str]:
    """`mark` is the mark as it is printed: `-`, or the number of the list, as wide as the widest of the list.
    The lines after the first begin under the first word of the item."""
    space = "  " * b.level
    return fill(words(b), b.width, f"{space}{mark} ", space + " " * (len(mark) + 1))


def paragraphs(b: Block) -> list[list[str]]:
    """The words of each paragraph of a quote: a line with nothing after `>` ends one."""
    out: list[list[str]] = []
    cur: list[str] = []
    for line in b.lines:
        ws = [w for w in line.split(" ") if w]
        if ws:
            cur += ws
        elif cur:
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return out


def quote(b: Block) -> list[str]:
    ps = paragraphs(b)
    if not ps:
        return fill([], b.width, "> ", "> ")
    out: list[str] = []
    for k, ws in enumerate(ps):
        if k:
            out.append(">")
        out += fill(ws, b.width, "> ", "> ")
    return out


def lines(b: Block, mark: str = "") -> list[str]:
    if b.kind == "title":
        return title(b)
    if b.kind == "item":
        return item(b, mark or b.mark)
    if b.kind == "quote":
        return quote(b)
    return b.lines if b.kind == "plain" else fill(words(b), b.width)


@dataclass
class _List:
    level: int
    numbered: bool
    start: int
    members: list[int] = field(default_factory=list)   # indices of the blocks


def list_marks(blocks: list[Block]) -> list[str]:
    """The mark of each block, as it is printed. Numbers count up from the first one typed in a list, and all the
    numbers of a list are as wide as the widest of them. A list ends with a block that isn't an item, with an item
    less deep than it, or with a `-` item on its level. Deeper items have lists of their own."""
    marks = [""] * len(blocks)
    lists: list[_List] = []
    stack: list[_List] = []
    for i, b in enumerate(blocks):
        if b.kind != "item":
            stack = []
            continue
        while stack and stack[-1].level > b.level:
            stack.pop()
        numbered = b.mark != "-"
        if stack and stack[-1].level == b.level and stack[-1].numbered and numbered:
            cur = stack[-1]
        else:
            if stack and stack[-1].level == b.level:
                stack.pop()
            cur = _List(b.level, numbered, int(b.mark[:-1]) if numbered else 0)
            stack.append(cur)
            lists.append(cur)
        cur.members.append(i)
    for lst in lists:
        if not lst.numbered:
            for i in lst.members:
                marks[i] = blocks[i].mark
            continue
        nums = [f"{lst.start + k}." for k in range(len(lst.members))]
        width = max(map(len, nums))
        for i, s in zip(lst.members, nums):
            marks[i] = s.rjust(width)
    return marks


def page(blocks: list[Block]) -> list[str]:
    """All blocks with an empty line between them, but none between the items of a list."""
    marks = list_marks(blocks)
    out: list[str] = []
    for i, b in enumerate(blocks):
        if i > 0 and not b.kind == blocks[i - 1].kind == "item":
            out.append("")
        out += lines(b, marks[i])
    return out
