import sys


def pack(text: str) -> str:
    """Runs of 4 to 29 equal characters become `~`, a letter for the length (a is 4, z is 29), and
    the character. A `~` outside such a run is doubled."""
    out = ""
    at = 0
    while at < len(text):
        run = 1
        while at + run < len(text) and run < 29 and text[at + run] == text[at]:
            run += 1
        if run >= 4:
            out += "~" + chr(ord("a") + run - 4) + text[at]
        elif text[at] == "~":
            out += "~~" * run
        else:
            out += text[at] * run
        at += run
    return out


def unpack(data: str) -> str | None:
    """None if `data` was not made by `pack`."""
    out = ""
    at = 0
    while at < len(data):
        if data[at] != "~":
            out += data[at]
            at += 1
        elif at + 1 < len(data) and data[at + 1] == "~":
            out += "~"
            at += 2
        elif at + 2 < len(data) and "a" <= data[at + 1] <= "z":
            out += data[at + 2] * (ord(data[at + 1]) - ord("a") + 4)
            at += 3
        else:
            return None
    return out


def main() -> None:
    """Each line is `pack TEXT` or `unpack DATA`."""
    for line in sys.stdin.read().split("\n"):
        word, _, rest = line.partition(" ")
        if word == "pack":
            print(pack(rest))
        elif word == "unpack":
            text = unpack(rest)
            print("damaged" if text is None else text)


if __name__ == "__main__":
    main()
