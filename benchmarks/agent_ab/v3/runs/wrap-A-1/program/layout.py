"""Puts blocks on the page."""
from blocks import Block


def words_of(lines: list[str]) -> list[str]:
    return [w for line in lines for w in line.split(" ") if w]


def words(b: Block) -> list[str]:
    return words_of(b.lines)


def fill(words: list[str], width: int, first: str = "", rest: str = "") -> list[str]:
    """Lines with as many words as there is room for. `first` stands before the first line, and `rest` before the others.
    A word that is longer than the room of a line begins on a new line (or right after `first`), and is cut there
    into pieces that fill the lines; what follows goes on after its last piece."""
    out, line, empty = [], first, True
    for w in words:
        if not empty and len(line) + 1 + len(w) <= width:
            line += " " + w
            continue
        if not empty:
            out.append(line)
            line, empty = rest, True
        while len(w) > width - len(line):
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


def marks(blocks: list[Block]) -> dict[int, str]:
    """The marks of the items, by their place in `blocks`. The numbers of a list are counted: the first item has the
    number that was typed, each further one has one more than the one before. They are as wide as the widest of them."""
    lists: list[list[int]] = []                  # the numbers of each list
    where: dict[int, tuple[int, int]] = {}       # place of an item -> (its list, its number)
    current: dict[int, int] = {}                 # level -> the list that is open there
    for i, b in enumerate(blocks):
        if b.kind != "item":
            current.clear()
            continue
        for level in [lv for lv in current if lv > b.level]:
            del current[level]                   # a less deep item ends the lists that are deeper
        if b.mark == "-":
            current.pop(b.level, None)           # a `-` item on the same level ends its list
            continue
        if b.level in current:
            n_list = current[b.level]
            n = lists[n_list][-1] + 1
        else:
            n_list = len(lists)
            lists.append([])
            current[b.level] = n_list
            n = int(b.mark[:-1])
        lists[n_list].append(n)
        where[i] = (n_list, n)
    widths = [max(len(str(n)) for n in ns) for ns in lists]
    result = {i: "-" for i, b in enumerate(blocks) if b.kind == "item" and b.mark == "-"}
    for i, (n_list, n) in where.items():
        result[i] = f"{n:>{widths[n_list]}}."
    return result


def item(b: Block, mark: str) -> list[str]:
    first = f"{'  ' * b.level}{mark} "
    return fill(words(b), b.width, first, " " * len(first))


def quote(b: Block) -> list[str]:
    """The paragraphs of the quote, with a line `>` between two of them. Empty lines of the text are the ends of paragraphs."""
    paragraphs: list[list[str]] = [[]]
    for line in b.lines:
        if line == "":
            paragraphs.append([])
        else:
            paragraphs[-1].append(line)
    out: list[str] = []
    for p in paragraphs:
        if p:
            if out:
                out.append(">")
            out += fill(words_of(p), b.width, "> ", "> ")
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
    marked = marks(blocks)
    out: list[str] = []
    for i, b in enumerate(blocks):
        if i > 0 and not b.kind == blocks[i - 1].kind == "item":
            out.append("")
        out += lines(b, marked.get(i, ""))
    return out
