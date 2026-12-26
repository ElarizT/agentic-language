"""Takes a text apart into blocks: titles, paragraphs, items of lists, quotes, and parts that stay as they are."""
import re
from dataclasses import dataclass, field

ITEM = re.compile(r"( *)(-|[0-9]{1,3}\.) +([^ ].*)")
WIDTH = re.compile(r"\.width ([2-9][0-9])")
DEEPEST = 4


@dataclass
class Block:
    kind: str               # "title", "text", "item", "quote" or "plain"
    width: int              # of the page, where the block begins
    lines: list[str] = field(default_factory=list)
    level: int = 0          # of an item: 0 is the outermost
    mark: str = ""          # of an item: `-` or `3.`
    number: int = 0         # of a numbered item: the number it counts as


class Reader:
    def __init__(self) -> None:
        self.blocks: list[Block] = []
        self.width = 60
        self.open = ""              # the kind of the last block, if the next line can still belong to it
        self.plain = False          # between two lines ```?
        self.lists: dict[int, list[Block]] = {}   # per level: the numbered items of the list going on
        self.groups: list[list[Block]] = []       # all numbered lists

    def new(self, kind: str, *lines: str, level: int = 0, mark: str = "", number: int = 0) -> Block:
        if kind != "item":
            self.lists.clear()
        b = Block(kind, self.width, list(lines), level, mark, number)
        self.blocks.append(b)
        self.open = kind
        return b

    def deepest(self) -> int:
        """How deep the next item can be: one level more than the item before it."""
        last = self.blocks[-1] if self.blocks else None
        return min(DEEPEST, last.level + 1) if last and last.kind == "item" else 0

    def item(self, indent: str, mark: str, text: str) -> None:
        level = min(len(indent) // 2, self.deepest())
        for deeper in [k for k in self.lists if k > level]:
            del self.lists[deeper]
        if mark == "-":
            self.lists.pop(level, None)
            self.new("item", text, level=level, mark=mark)
            return
        if level in self.lists:
            lst = self.lists[level]
            number = lst[-1].number + 1
        else:
            lst = self.lists[level] = []
            self.groups.append(lst)
            number = int(mark[:-1])
        lst.append(self.new("item", text, level=level, mark=mark, number=number))

    def line(self, line: str) -> None:
        if self.plain:
            if line == "```":
                self.plain = False
            else:
                self.blocks[-1].lines.append(line)
        elif line == "```":
            self.new("plain")
            self.plain = True
        elif line.strip(" ") == "":
            self.open = ""
        elif m := WIDTH.fullmatch(line):
            self.width = int(m[1])
            self.open = ""
        elif line.startswith("# "):
            self.new("title", line[2:])
        elif m := ITEM.fullmatch(line):
            self.item(m[1], m[2], m[3])
        elif line == ">" or line.startswith("> "):
            if self.open == "quote":
                self.blocks[-1].lines.append(line[2:])
            else:
                self.new("quote", line[2:])
        elif self.open in ("text", "item"):
            self.blocks[-1].lines.append(line)
        else:
            self.new("text", line)


def read(text: str) -> list[Block]:
    reader = Reader()
    lines = text.split("\n")
    for line in lines[:-1] if lines[-1] == "" else lines:
        reader.line(line)
    for group in reader.groups:
        width = len(str(max(b.number for b in group)))
        for b in group:
            b.mark = f"{b.number:>{width}}."
    return reader.blocks
