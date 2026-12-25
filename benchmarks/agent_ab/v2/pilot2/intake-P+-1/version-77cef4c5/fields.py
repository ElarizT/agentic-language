"""Splits a line into its fields."""


class Refused(Exception):
    """An order that can't be taken; the text is the reason."""


def split(line: str) -> list[str]:
    """Splits at commas. A field that begins with `"` is in quotes: it ends at the
    next `"` that is not doubled (`""` stands for one quote), and a comma inside
    it is text. Any other quote is refused."""
    fields: list[str] = []
    n = len(line)
    pos = 0
    while True:
        if pos < n and line[pos] == '"':
            pos += 1
            text: list[str] = []
            while True:
                if pos >= n:
                    raise Refused("quote")          # closing quote missing
                if line[pos] == '"':
                    if pos + 1 < n and line[pos + 1] == '"':
                        text.append('"')
                        pos += 2
                        continue
                    pos += 1                        # the closing quote
                    break
                text.append(line[pos])
                pos += 1
            fields.append("".join(text))
            if pos < n and line[pos] != ",":
                raise Refused("quote")              # something after the closing quote
        else:
            end = line.find(",", pos)
            if end == -1:
                end = n
            text_plain = line[pos:end]
            if '"' in text_plain:
                raise Refused("quote")
            fields.append(text_plain)
            pos = end
        if pos >= n:
            return fields
        pos += 1                                    # skip the comma
