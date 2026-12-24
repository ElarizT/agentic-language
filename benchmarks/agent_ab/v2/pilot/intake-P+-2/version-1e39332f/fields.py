"""Splits a line into its fields."""


class Refused(Exception):
    """An order that can't be taken; the text is the reason."""


def split(line: str) -> list[str]:
    """The fields of the line, without the quotes around them.

    A field that begins with `"` runs to the closing `"`; `""` inside it is one quote.
    Any other quote is refused. All quotes are checked before the number of fields.
    """
    fields: list[str] = []
    n = len(line)
    start = 0
    while True:
        if start < n and line[start] == '"':
            text: list[str] = []
            i = start + 1
            while True:
                if i >= n:
                    raise Refused("quote")           # no closing quote
                if line[i] == '"':
                    if i + 1 < n and line[i + 1] == '"':
                        text.append('"')
                        i += 2
                        continue
                    break                             # the closing quote
                text.append(line[i])
                i += 1
            i += 1                                    # past the closing quote
            if i < n and line[i] != ",":
                raise Refused("quote")                # something after the closing quote
            fields.append("".join(text))
            end = i
        else:
            end = line.find(",", start)
            if end == -1:
                end = n
            text_plain = line[start:end]
            if '"' in text_plain:
                raise Refused("quote")
            fields.append(text_plain)
        if end == n:
            return fields
        start = end + 1
