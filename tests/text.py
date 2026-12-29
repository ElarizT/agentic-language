#!/usr/bin/env python3
"""Text against Python: lengths, positions, slices, searches and quoting count characters, for any bytes.

usage: tests/text.py [--n 12] [--seed 0] [--jobs 4] [--bin target/release/oopsie]
Python decodes the same bytes with `surrogateescape`, which also gives every broken byte a character of its
own. The interpreter, native code and sanitized native code (with loops split over threads) must print what
Python computes. A failing program is kept and its path printed.
"""
import argparse, concurrent.futures as cf, os, random, shutil, subprocess, sys, tempfile

LETTERS = ["a", "b", "zo", " ", "\n", '"', "\\", "0", "\x01", "\x7f", "é", "ü", "ß", "\xad", "e\u0301", "→", "字", "\u2028", "\u200b", "\ufeff", "😀", "\U0010ffff", "\ue000"]
BROKEN = [b"\xc3", b"\xa9", b"\xe2\x82", b"\xac", b"\xf0\x9f", b"\x98\x80", b"\xff", b"\xed\xa0\x80", b"\xc0\x80", b"\xf5", b"\xf4\x90\x80\x80", b"\xe0\x9f\xbf"]
HEAD = """fn both(s: str) -> int {
  var h = 7
  for i in 0..len(s) { h = (h * 31 + code(s, i) * 5 + code(s, len(s) - 1 - i)) % 1000003 }
  return h
}
fn grow(parts: [str]) -> str {
  var s = ""
  var seen = ""
  for p in parts {
    s += p
    let n = len(s)
    seen += f"{n},"
    if n > 0 { seen += f"{code(s, n - 1)},{code(s, n / 2)};" }
  }
  return seen
}
fn mixed(parts: [str], n: int) -> int {
  var t = 0
  for i in 0..n { t += code(parts[i % len(parts)], i % 3) * (i % 11) + len(parts[i % len(parts)]) }
  return t
}
"""

dec = lambda b: b.decode("utf-8", "surrogateescape")
enc = lambda s: s.encode("utf-8", "surrogateescape")


def visible(c):
    if c < 0x300:
        return 0x20 <= c < 0x7f or (c > 0xa0 and c != 0xad)
    hidden = [(0x300, 0x36f), (0x2000, 0x200f), (0x2028, 0x202f), (0x205f, 0x206f), (0x20d0, 0x20ff), (0x3000, 0x3000), (0xd800, 0xf8ff), (0xfe00, 0xfe0f), (0xfeff, 0xfeff), (0xfff0, 0xffff), (0xe0000, 0x10ffff)]
    return not any(a <= c <= b for a, b in hidden)


def quote(s):
    known = {'"': '\\"', "\\": "\\\\", "\n": "\\n", "\t": "\\t", "\r": "\\r"}
    return '"' + "".join(known.get(c) or (c if visible(ord(c)) else "\\x%02x" % enc(c)[0] if len(enc(c)) == 1 else "\\u{%x}" % ord(c)) for c in s) + '"'


class Gen:
    def __init__(self, seed):
        self.r = random.Random(seed)
        self.src, self.want = [], []

    def text(self, most):
        r, o = self.r, b""
        some = r.sample(LETTERS, r.randint(1, 6)) + r.sample(BROKEN, r.choice([0, 0, 1, 4]))
        for _ in range(r.randint(0, most)):
            c = r.choice(some)
            o += c if isinstance(c, bytes) else c.encode()
        return o

    def lit(self, b):
        """The same text can be written in several ways."""
        o = ""
        for c in dec(b):
            raw = enc(c)
            if c in '"\\':
                o += "\\" + c
            elif c == "\n":
                o += "\\n"
            elif len(raw) == 1 and not 32 <= raw[0] < 127:
                o += "\\x%02x" % raw[0]
            elif len(raw) > 1 and self.r.random() < .3:
                o += self.r.choice(["".join("\\x%02x" % x for x in raw), "\\u{%x}" % ord(c)])
            else:
                o += c
        return f'"{o}"'

    def say(self, code, value):
        self.src.append(f"  print({code})")
        self.want.append(value)

    def one(self, n):
        r = self.r
        b = self.text(r.choice([4, 20, 60, 400]))
        s, v = dec(b), f"s{n}"
        self.src.append(f"  let {v} = {self.lit(b)}")
        num = lambda x: str(x)
        flag = lambda x: "true" if x else "false"
        plain = lambda t: enc(t)
        ops = r.randint(3, 9)
        for _ in range(ops):
            i, j = sorted((r.randint(0, len(s)), r.randint(0, len(s))))
            x, y = sorted((r.randint(0, len(b)), r.randint(0, len(b))))
            part = r.choice([s[i:j], s[i:i + 2], dec(self.text(2))])
            at = b.find(enc(part))
            # A match may begin in the middle of a character: then it's the position of that character.
            pos = next((k for k in range(len(s)) if len(enc(s[:k + 1])) > at), 0)
            z = self.lit(enc(part))
            r.choice([
                lambda: self.say(f'f"{{len({v})}} {{byte_len({v})}}"', num(len(s)) + " " + num(len(b))),
                lambda: self.say(f"slice({v}, {i}, {j})", plain(s[i:j])),
                lambda: self.say(f"byte_slice({v}, {x}, {y})", b[x:y]),
                lambda: self.say(f"code({v}, {i})", num(ord(s[i]))) if i < len(s) else None,
                lambda: self.say(f"chr(code({v}, {i})) == slice({v}, {i}, {i} + 1)", "true") if i < len(s) else None,
                lambda: self.say(f"byte_at({v}, {x})", num(b[x])) if x < len(b) else None,
                lambda: self.say(f"index_of({v}, {z}) ?? -1", num(-1 if at < 0 else pos)),
                lambda: self.say(f"contains({v}, {z})", flag(at >= 0)),
                lambda: self.say(f'len(split({v}, ""))', num(len(s))),
                lambda: self.say(f'split(slice({v}, {i}, min({i} + 9, len({v}))), "")', "[" + ", ".join(quote(c) for c in s[i:i + 9]) + "]"),
                lambda: self.say(f"[{v}]", "[" + quote(s) + "]"),
                lambda: self.say(f"both({v})", num(self.both(s))),
                lambda: self.say(f"upper(slice({v}, {i}, {j}))", b"".join(enc(c).upper() if c < "\x80" else enc(c) for c in s[i:j])),
            ])()
        if r.random() < .5:
            parts, all_, seen = [self.text(r.choice([1, 3, 40])) for _ in range(r.randint(1, 9))], b"", ""
            for p in parts:
                all_ += p
                t = dec(all_)
                seen += f"{len(t)},"
                if t:
                    seen += f"{ord(t[-1])},{ord(t[len(t) // 2])};"
            self.say(f"grow([{', '.join(map(self.lit, parts))}])", seen)

    def both(self, s):
        h = 7
        for i in range(len(s)):
            h = (h * 31 + ord(s[i]) * 5 + ord(s[-1 - i])) % 1000003
        return h

    def program(self):
        for n in range(30):
            self.one(n)
        # Threads that see long texts for the first time at the same time.
        for k in range(6):
            parts = [t for t in (self.text(300) for _ in range(9)) if len(dec(t)) > 2] or [b"abc"]
            self.src.append(f"  let p{k} = [{', '.join(map(self.lit, parts))}]")
            ts = [dec(t) for t in parts]
            self.say(f"mixed(p{k}, 5000)", str(sum(ord(ts[i % len(ts)][i % 3]) * (i % 11) + len(ts[i % len(ts)]) for i in range(5000))))
        want = b"".join((w if isinstance(w, bytes) else w.encode()) + b"\n" for w in self.want)
        return HEAD + "fn main() uses io {\n" + "\n".join(self.src) + "\n}\n", want


def one(a, seed, d):
    f = f"{d}/{seed}.oopsie"
    src, want = Gen(seed).program()
    open(f, "w").write(src)
    env = {**os.environ, "OOPSIE_THREADS": "4"}
    run = lambda *cmd: subprocess.run(cmd, capture_output=True, timeout=120, env=env)
    built = run(a.bin, "build", "--emit-c", f, "-o", f"{d}/{seed}.c")
    if built.returncode:
        return seed, "does not compile: " + (built.stdout + built.stderr).decode(errors="replace")[:600]
    flags = ["-DR_PLAIN_ALLOC", "-DR_WORTH=0", "-g", "-O1", "-std=gnu11", "-w", "-fno-sanitize=alignment", f"{d}/{seed}.c", "-lm", "-lpthread"]
    ways = [("interpreter", [a.bin, "run", f]), ("native", [a.bin, "run", "--native", f])]
    for kind in ("address,undefined", "thread"):
        exe = f"{d}/{seed}-{kind[:6]}"
        cc = run("gcc", f"-fsanitize={kind}", *flags, "-o", exe)
        if cc.returncode:
            return seed, "gcc: " + cc.stderr.decode(errors="replace")[:600]
        ways.append((f"{kind} sanitizer", [exe]))
    for what, cmd in ways:
        p = run(*cmd)
        if p.stdout != want or p.returncode or b"anitizer" in p.stderr:
            x, y = p.stdout.split(b"\n"), want.split(b"\n")
            k = next((k for k, (g, w) in enumerate(zip(x, y)) if g != w), min(len(x), len(y)))
            return seed, f"{what}: exit {p.returncode}, line {k + 1}: {(x + [b''])[k][:200]!r}, not {(y + [b''])[k][:200]!r}\n{p.stderr.decode(errors='replace')[:1500]}"
    for x in (f, f"{d}/{seed}.c", f"{d}/{seed}-addres", f"{d}/{seed}-thread"):
        os.remove(x)
    return seed, ""


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--n", type=int, default=12)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--bin", default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "target/release/oopsie"))
    a = p.parse_args()
    d = tempfile.mkdtemp(prefix="oopsie-text-")
    bad = 0
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        for seed, why in ex.map(lambda s: one(a, s, d), range(a.seed, a.seed + a.n)):
            if why:
                bad += 1
                print(f"--- {d}/{seed}.oopsie\n{why}")
    print(f"{a.n - bad} of {a.n} programs print what Python computes")
    if not bad:
        shutil.rmtree(d)
    sys.exit(bad > 0)
