"""Splits a line into its fields."""


class Refused(Exception):
    """An order that can't be taken; the text is the reason."""


def split(line: str) -> list[str]:
    """Fields are parted by commas. Spaces around a field or around its quotes are not part of it. In quotes a comma is text, and `""` is one quote."""
    out, i = [], 0
    while True:
        while line[i:i + 1] == " ":
            i += 1
        if line[i:i + 1] == '"':
            i += 1
            field = ""
            while True:
                end = line.find('"', i)
                if end < 0:
                    raise Refused("quote")
                field += line[i:end]
                i = end + 1
                if line[i:i + 1] != '"':
                    break
                field += '"'
                i += 1
            while line[i:i + 1] == " ":
                i += 1
            if line[i:i + 1] not in ("", ","):
                raise Refused("quote")
        else:
            end = line.find(",", i)
            if end < 0:
                end = len(line)
            field = line[i:end].rstrip(" ")
            if '"' in field:
                raise Refused("quote")
            i = end
        out.append(field)
        if i >= len(line):
            return out
        i += 1
