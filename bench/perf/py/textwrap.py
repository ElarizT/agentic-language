def to_upper_chars(s: str) -> str:
    out = ""
    for ch in s:
        c = ord(ch)
        if 97 <= c <= 122:
            out = out + chr(c - 32)
        else:
            out = out + chr(c)
    return out


def wrap_words(ws, width: int):
    out = []
    line = ""
    empty = True
    for w in ws:
        if not empty and len(line) + 1 + len(w) > width:
            out.append(line)
            line = ""
            empty = True
        if empty:
            line = line + w
        else:
            line = line + " " + w
        empty = False
    if not empty:
        out.append(line)
    return out


def main():
    vocab = [
        "alpha", "bravo", "charlie", "delta", "echo", "foxtrot", "golf", "hotel",
        "india", "juliet", "kilo", "lima", "mike", "november", "oscar", "papa",
    ]
    n_vocab = len(vocab)
    seed = 42
    total_lines = 0
    total_chars = 0
    h = 0

    for p in range(2500):
        parts = ["  "]
        for j in range(40):
            seed = (seed * 48271) % 2147483647
            parts.append(vocab[seed % n_vocab])
            if j < 39:
                parts.append(" ")
        parts.append("  ")
        cleaned = "".join(parts).strip()
        ws = cleaned.split(" ")
        if p % 5 == 0:
            transformed = [to_upper_chars(w) for w in ws]
        else:
            transformed = ws
        lines = wrap_words(transformed, 60)
        joined = "\n".join(lines)
        total_lines += len(lines)
        total_chars += len(joined)
        h = (h * 31 + ord(joined[0]) + ord(joined[-1])) % 1000000007

    print(f"{total_lines} {total_chars} {h}")


if __name__ == "__main__":
    main()
