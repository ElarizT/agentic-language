"""Splits a line into its fields."""


class Refused(Exception):
    """An order that can't be taken; the text is the reason."""


def split(line: str) -> list[str]:
    """Split at the commas that are not in quotes.

    A field that begins with `"` is in quotes: it ends at the next `"` that
    isn't doubled, `""` stands for one quote, and the closing quote must be
    followed by a comma or the end of the line. Any other quote is an error.
    """
    fields: list[str] = []
    i = 0
    n = len(line)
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
                    i += 1                          # the closing quote
                    break
                buf.append(line[i])
                i += 1
            if i < n and line[i] != ",":
                raise Refused("quote")              # text after the closing quote
            fields.append("".join(buf))
        else:
            j = line.find(",", i)
            if j == -1:
                j = n
            text = line[i:j]
            if '"' in text:
                raise Refused("quote")
            fields.append(text)
            i = j
        if i >= n:
            return fields
        i += 1                                      # skip the comma
