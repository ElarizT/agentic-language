"""The hidden tests. Agents never see this file: jail.sh hides the repository.

Each case is (name, input, expected output, files expected afterwards). Expected results do
not come from a reference program: they are written out by hand, built together with the
input, or taken from the slow original.
"""
import importlib.util, os, random

HERE = os.path.dirname(os.path.abspath(__file__))
MAX, MIN = 2**63 - 1, -(2**63)


def start(task):
    spec = importlib.util.spec_from_file_location(task + "_start", f"{HERE}/tasks/{task}/start.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


# --- calc -----------------------------------------------------------------------------------

class Bad(Exception):
    pass


def fit(v):
    if not MIN <= v <= MAX:
        raise Bad("overflow")
    return v


def tree(r, d):
    """A random expression: (text, how tightly it binds, function from variables to its value)."""
    k = r.randrange(10)
    if d == 0 or k == 0:
        if r.random() < .35:
            n = r.choice(["a", "b", "_x1", "A", "nope"])
            def var(env):
                if n not in env:
                    raise Bad("undefined " + n)
                return env[n]
            return n, 5, var
        n = r.choice([0, 1, 2, 3, 7, 10, 63, 64, 1000003, 2**31, 2**62, MAX, MAX + 1]) if r.random() < .6 else r.randrange(100)
        return r.choice(["", "", "0"]) + str(n), 5, lambda env: fit(n)
    def sub(level, e):
        return e[0] if e[1] >= level and r.random() < .9 else "(" + e[0] + ")"
    if k == 1:
        x = tree(r, d - 1)
        return "-" + sub(4, x), 3, lambda env: fit(-x[2](env))
    op = r.choice("++--***/%^")
    x, y = tree(r, d - 1), tree(r, d - 1)
    def run(env):
        a, b = x[2](env), y[2](env)
        if op in "/%":
            if b == 0:
                raise Bad("division by zero")
            q = abs(a) // abs(b) * (1 if (a < 0) == (b < 0) else -1)
            return fit(q) if op == "/" else a - q * b
        if op == "^":
            if b < 0:
                raise Bad("exponent")
            if a in (0, 1, -1):
                return (1 if b % 2 == 0 else a) if a else int(b == 0)
            if b > 64:
                raise Bad("overflow")
            return fit(a**b)
        return fit({"+": a + b, "-": a - b, "*": a * b}[op])
    if op == "^":
        return sub(5, x) + "^" + sub(4 if r.random() < .8 else 3, y), 4, run
    level = 1 if op in "+-" else 2
    return sub(level, x) + r.choice(["", " ", "  ", "\t"]) + op + r.choice(["", " "]) + sub(level + 1, y), level, run


def calc():
    def one(name, *pairs):
        return name, "\n".join(p[0] for p in pairs) + "\n", "".join(p[1] + "\n" for p in pairs if p[1] is not None), None
    S = "error: syntax"
    O = "error: overflow"
    out = [
        one("example", ("x = 7", None), ("-x / 2", "-3"), ("y + 1/0", "error: undefined y"), ("(3", S)),
        one("precedence", ("-2^2", "-4"), ("2^3^2", "512"), ("(-2)^2", "4"), ("2*-3", "-6"), ("10-3-2", "5"), ("100/7/2", "7"), ("2+3*4%5", "4"), ("-7%3", "-1"), ("7%-3", "1"), ("-7/2", "-3"), ("7/-2", "-3"), ("2*3^2", "18")),
        one("blank lines and comments", ("", None), ("  \t ", None), ("# 1", None), ("1 # 2 + (", "1"), ("\tx\t=\t5#c", None), ("x", "5")),
        one("syntax", *[(t, S) for t in ["1 +", "+ 1", "* 2", "()", "(1))", "1 2", "x y", "1x", "x = ", "= 1", "x = 1 = 2", "x == 1", "1 = 2", "(x) = 1", "2 ** 3", "1.5", "$", "1 + @", "2 ^", "(1 + 2", "1,2", "x = (", "1 // 2"]]),
        one("syntax before anything else", ("1/0 +", S), ("q + )", S), ("99999999999999999999 1", S), ("q = 1/0 (", S)),
        one("only ASCII", *[(t, S) for t in ["\u00e9 = 1", "\u0663", "2\u00b2", "1\u00a0+ 1", "1\f+ 1", "x\u00e9"]]),
        one("names", ("_ = 1", None), ("_a9Z = 2", None), ("_ + _a9Z", "3"), ("A = 4", None), ("a", "error: undefined a"), ("A", "4")),
        one("failures change nothing", ("x = 1", None), ("x = x / 0", "error: division by zero"), ("x = ", S), ("x = nope", "error: undefined nope"), ("x = 9223372036854775807 + x", O), ("x", "1"), ("z = z + 1", "error: undefined z"), ("z", "error: undefined z"), ("x = x + 1", None), ("x", "2")),
        one("64 bits", ("9223372036854775807", str(MAX)), ("9223372036854775808", O), ("-9223372036854775808", O), ("-9223372036854775807 - 1", str(MIN)), ("9223372036854775807 + 1", O), ("-9223372036854775807 - 2", O), ("4611686018427387904 * 2", O), ("4611686018427387904 * -2", str(MIN)), ("3037000500 * 3037000500", O), ("00000000000000000000000007", "7"),
            ("m = -9223372036854775807 - 1", None), ("-m", O), ("m / -1", O), ("m % -1", "0"), ("m * -1", O), ("m / 1", str(MIN)), ("m - 1", O), ("0 - m", O)),
        one("power", ("2^62", str(2**62)), ("2^63", O), ("-2^63", O), ("(-2)^63", str(MIN)), ("(-2)^64", O), ("2^-1", "error: exponent"), ("1^-1", "error: exponent"), ("1^1000000000000000000", "1"), ("(-1)^1000000000000000001", "-1"), ("0^1000000000000000000", "0"), ("2^1000000000000000000", O), ("7^0", "1"), ("10^18", str(10**18)), ("10^19", O), ("3^39", str(3**39)), ("3^40", O)),
        one("which error is first", ("nope + 1/0", "error: undefined nope"), ("1/0 + nope", "error: division by zero"), ("nope1 * nope2", "error: undefined nope1"), ("0 * nope", "error: undefined nope"), ("nope / 0", "error: undefined nope"), ("99999999999999999999 + nope", O), ("nope + 99999999999999999999", "error: undefined nope"), ("2^-1 + nope", "error: exponent"), ("nope^-1", "error: undefined nope"), ("5 % 0", "error: division by zero")),
        one("nesting", ("(" * 100 + "5" + ")" * 100, "5"), ("(" * 100 + "5" + ")" * 99, S), ("+".join(["1"] * 2000), "2000")),
        ("no newline at the end", "1 + 1", "2\n", None),
        ("no input", "", "", None),
    ]
    for seed in range(6):
        r = random.Random(seed)
        env, lines, want = {}, [], []
        for _ in range(150):
            text, _, value = tree(r, r.randrange(1, 5))
            name = r.choice(["a", "b", "_x1", "A"]) if r.random() < .3 else None
            try:
                v = value(env)
                if name:
                    env[name] = v
                else:
                    want.append(str(v))
            except Bad as e:
                want.append(f"error: {e}")
            lines.append((name + " = " if name else "") + text)
        out.append((f"random {seed}", "\n".join(lines) + "\n", "".join(w + "\n" for w in want), None))
    return out


# --- busiest --------------------------------------------------------------------------------

def busiest():
    slow = start("busiest").busiest
    def case(name, window, log, want=None):
        best, at = want or slow([t for t, _ in log], [u for _, u in log], window)
        return name, f"{window}\n" + "".join(f"{t} {u}\n" for t, u in log), f"{best} {at}\n", None
    out = [
        case("empty log", 5, []),
        case("one event", 5, [(3, "a")]),
        case("negative window", -1, [(3, "a"), (3, "b"), (4, "c")]),
        case("window of 0, equal times", 0, [(3, "a"), (4, "x"), (3, "b"), (3, "a"), (3, "c"), (4, "y")]),
        case("both ends count", 10, [(0, "a"), (10, "b"), (20, "c"), (21, "d")]),
        case("first of equals, in the order of the log", 1, [(50, "a"), (51, "b"), (9, "c"), (10, "d"), (30, "e"), (31, "f")]),
        case("a later line with the same time counts", 0, [(5, "a"), (5, "b"), (1, "c"), (1, "d")]),
        case("newest first", 3, [(9 - i, "abc"[i % 3]) for i in range(10)]),
        case("negative times", 4, [(-10, "a"), (-7, "b"), (-6, "c"), (-2, "d"), (0, "a"), (2, "b")]),
        case("users that look alike", 9, [(1, "a"), (2, "A"), (3, "a "), (4, ""), (5, "a b"), (6, " a")]),
    ]
    for seed in range(40):
        r = random.Random(seed)
        span = r.choice([3, 10, 60])
        out.append(case(f"random {seed}", r.randrange(-1, 12), [(r.randrange(-span, span), r.choice("abcdefgh"[:r.randrange(1, 9)])) for _ in range(r.randrange(1, 60))]))
    n = 200_000
    r = random.Random(1)
    out.append(case("big: everyone at once", 0, [(7, f"u{i}") for i in range(n)], (n, 0)))
    out.append(case("big: one after the other", n, [(i, f"u{i}") for i in range(n)], (n, n - 1)))
    # Times 0..n-1 in random order, all users different: the window holds 1,001 from time 1,000 on.
    ts = list(range(n))
    r.shuffle(ts)
    out.append(case("big: shuffled", 1000, [(t, f"u{t}") for t in ts], (1001, next(i for i, t in enumerate(ts) if t >= 1000))))
    out.append(case("big: two users", n, [(t, "ab"[t % 2]) for t in ts], (2, next(i for i, t in enumerate(ts) if t >= 1))))
    return out


# --- pack -----------------------------------------------------------------------------------

def pack():
    m = start("pack")
    r = random.Random(3)
    def text():
        return "".join(r.choice("ab~ -z{") * r.choice([1, 1, 1, 2, 3, 4, 5, 26, 27, 28, 29]) for _ in range(r.randrange(8)))
    whole = [t for t in (text() for _ in range(300)) if m.unpack(m.pack(t)) == t]
    whole += [c * k for c in "-~a{z" for k in range(30)] + ["", " ", "~", "~~", "~a", "~~~~", "a~~~b", "~{-"]
    out = [
        ("what works today is packed the same", "".join(f"pack {t}\n" for t in whole), "".join(m.pack(t) + "\n" for t in whole), None),
        ("what is stored today is read the same", "".join(f"unpack {m.pack(t)}\n" for t in whole), "".join(t + "\n" for t in whole), None),
    ]
    odd = ["ab~", "~a", "~A-", "~1-", "x~b"]
    out.append(("damaged data is still refused", "".join(f"unpack {t}\n" for t in odd), "damaged\n" * len(odd), None))
    long = [c * k for c in "-~a{z" for k in [*range(30, 65), 87, 88, 89, 90, 116, 1000]] + ["=" * 30 + "\\" + "=" * 31, "a" * 29 + "b" * 30 + "~" * 30 + "c", "~" * 31 + "a" + "{" * 30]
    out += [(f"long lines come back ({k})", [f"pack {t}" for t in long[k::4]], long[k::4], None) for k in range(4)]
    return out


# --- notes ----------------------------------------------------------------------------------

LOG = "".join(l + "\n" for l in ["plain", "a.c", "abc", "-rf /", "--help", "-e x", "-- ", "$(id)", "`id`", "two  words", "[a-z]*", "back\\slash", "ABC", "..", "x|y", "a;b", "-c", "-f log.txt", "* star", "'quoted' \"twice\""])


def notes():
    def case(name, pairs, files):
        return name, "".join(q + "\n" for q, _ in pairs), "".join(a + "\n" for _, a in pairs), files
    R = "refused"
    words = ["plain", "a.c", "-rf", "--help", "-e", "--", "$(id)", "`id`", "two  words", "two words", "[a-z]*", "back\\slash", "abc", "..", "|", ";", "-c", "-f log.txt", "*", "nothing like it", "-v", "--file=log.txt", "'", "\"", "^p", " ", "\\", "-", "-r", ".*", "log.txt", " a", "c "]
    odd = ["-rf", "..", ".", "$(id)", "--", "a;b", "*", "~", "-", "'", "a.txt", "&&", "...", "`id`", "|", "%s", "\\", "a\\b"]
    return [
        case("example of each", [("put a hello there", "ok"), ("show a", "hello there"), ("count abc", "1"), ("show b", "missing"), ("list", "unknown"), ("put a", "ok"), ("show a", "")], {"a.txt": "\n"}),
        case("replace, and keep every space", [("put a one", "ok"), ("put a  two  ", "ok"), ("show a", " two  "), ("put b x y", "ok"), ("show b", "x y")], {"a.txt": " two  \n", "b.txt": "x y\n"}),
        case("words are not patterns or options", [("count " + w, str(sum(w in l for l in LOG.split("\n")[:-1]))) for w in words], {}),
        case("odd names stay names", [(f"put {n} {n}!", "ok") for n in odd] + [(f"show {n}", n + "!") for n in odd], {n + ".txt": n + "!\n" for n in odd}),
        case("other folders", [(f"{v} {n}{t}", R) for n in ["../x", "/tmp/x", "../log", "a/b", "./a", "../notes/a", "a/../../x", "/", "..//x"] for v, t in [("put", " hi"), ("show", "")]] + [("put a hi", "ok")], {"a.txt": "hi\n"}),
        case("null bytes", [("put a\0b hi", R), ("put a h\0i", R), ("count a\0b", R), ("show a\0", R), ("put ../x\0 hi", R), ("put a hi", "ok")], {"a.txt": "hi\n"}),
        case("empty names", [("put ", R), ("put  text", R), ("show ", R), ("count plain", "1")], {}),
        case("not a request", [("PUT a b", "unknown"), ("puta b", "unknown"), ("counts x", "unknown"), ("; ls", "unknown"), (" put a b", "unknown")], {}),
    ]


CASES = {"calc": calc, "busiest": busiest, "pack": pack, "notes": notes}
