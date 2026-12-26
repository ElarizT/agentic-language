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


class Reader:
    def __init__(self) -> None:
        self.blocks: list[Block] = []
        self.width = 60
        self.open = ""              # the kind of the last block, if the next line can still belong to it
        self.plain = False          # between two lines ```?

    def new(self, kind: str, *lines: str, level: int = 0, mark: str = "") -> None:
        self.blocks.append(Block(kind, self.width, list(lines), level, mark))
        self.open = kind

    def deepest(self) -> int:
        """How deep the next item can be: one level more than the item before it."""
        last = self.blocks[-1] if self.blocks else None
        return min(DEEPEST, last.level + 1) if last and last.kind == "item" else 0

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
            self.new("item", m[3], level=min(len(m[1]) // 2, self.deepest()), mark=m[2])
        elif line == ">" or line.startswith("> "):
            text = line[2:] if line[2:].strip(" ") else ""     # nothing after `>`: the end of a paragraph
            if self.open == "quote":
                self.blocks[-1].lines.append(text)
            else:
                self.new("quote", text)
        elif self.open in ("text", "item"):
            self.blocks[-1].lines.append(line)
        else:
            self.new("text", line)


def read(text: str) -> list[Block]:
    reader = Reader()
    lines = text.split("\n")
    for line in lines[:-1] if lines[-1] == "" else lines:
        reader.line(line)
    return reader.blocks
