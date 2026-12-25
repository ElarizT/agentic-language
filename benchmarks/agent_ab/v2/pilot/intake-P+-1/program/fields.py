"""Splits a line into its fields."""


class Refused(Exception):
    """An order that can't be taken; the text is the reason."""


def split(line: str) -> list[str]:
    """Splits at the commas that are not inside quotes.

    A field that begins with `"` runs to the closing `"`; inside it `""` is one quote
    and a comma is text. Any other quote is refused, and so is anything between the
    closing quote and the next comma. Quotes around a field are not part of it.
    """
    fields: list[str] = []
    i, n = 0, len(line)
    while True:
        if i < n and line[i] == '"':
            i += 1
            buf: list[str] = []
            while True:
                if i >= n:
                    raise Refused("quote")          # closing quote missing
                if line[i] == '"':
                    if i + 1 < n and line[i + 1] == '"':
                        buf.append('"')
                        i += 2
                        continue
                    i += 1
                    break
                buf.append(line[i])
                i += 1
            if i < n and line[i] != ",":
                raise Refused("quote")              # text after the closing quote
            fields.append("".join(buf))
        else:
            start = i
            while i < n and line[i] != ",":
                if line[i] == '"':
                    raise Refused("quote")          # quote in a field that doesn't begin with one
                i += 1
            fields.append(line[start:i])
        if i >= n:
            return fields
        i += 1                                      # the comma
