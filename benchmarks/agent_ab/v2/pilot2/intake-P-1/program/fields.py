"""Splits a line into its fields."""


class Refused(Exception):
    """An order that can't be taken; the text is the reason."""


def quoted(line: str, pos: int) -> tuple[str, int]:
    """The text of a quoted field whose opening quote is just before `pos`.

    Returns the text and the position just after the closing quote.
    `""` stands for one quote; a missing closing quote is refused.
    """
    chars: list[str] = []
    while True:
        if pos >= len(line):
            raise Refused("quote")
        if line[pos] != '"':
            chars.append(line[pos])
            pos += 1
        elif line.startswith('"', pos + 1):
            chars.append('"')
            pos += 2
        else:
            return "".join(chars), pos + 1


def split(line: str) -> list[str]:
    """The fields of a line; a field may be in quotes, where a comma is text."""
    fields: list[str] = []
    pos = 0
    while True:
        if line.startswith('"', pos):
            value, pos = quoted(line, pos + 1)
            if pos < len(line) and line[pos] != ",":
                raise Refused("quote")
        else:
            end = line.find(",", pos)
            if end == -1:
                end = len(line)
            value = line[pos:end]
            if '"' in value:
                raise Refused("quote")
            pos = end
        fields.append(value)
        if pos == len(line):
            return fields
        pos += 1          # skip the comma
