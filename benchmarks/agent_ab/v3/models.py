"""What the nine new tasks ask for, worked out a second time and in another way than in the reference solutions.
MODELS[task](lines, files) returns what has to be printed and the files afterwards, or None if the task doesn't say.
They are slow and don't care. Agents never see this file."""
import ast, copy, datetime, os, re, sqlite3, sys
from decimal import Decimal
from fractions import Fraction

sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "v2"))
from hidden import Ledger, No, Skip, Wholesale

NAME, ANY = r"[^ ]+", r"[^ ]+"


def digits(most, least=1):
    return rf"(?=[0-9]{{1,{most}}}(?: |$)){'0*[1-9][0-9]*' if least else '[0-9]+'}"


def talk(do, grammar, lines):
    """One answer for each line. `grammar`: what can follow each verb."""
    out = []
    for line in lines:
        verb, _, rest = line.partition(" ")
        try:
            if verb not in grammar:
                raise No("unknown")
            if not re.fullmatch(grammar[verb], line[len(verb):].removeprefix(" ") if line != verb + " " else "\0"):
                raise No("syntax")
            answer = do(verb, *(rest.split(" ") if rest else []))
        except No as e:
            answer = f"error: {e}"
        if answer is not None:
            out.append(answer)
    return "".join(a + "\n" for a in out)


# --- returns: every single piece --------------------------------------------------------------

class Shelf:
    def __init__(self):
        self.items, self.sales, self.buyers, self.short, self.n = {}, {}, {}, [], 0

    def item(self, name):
        if name not in self.items:
            raise No("item")
        return self.items[name]

    def watch(self, name):
        low = len(self.items[name]["pieces"]) < max(1, self.items[name]["min"])
        if low != (name in self.short):
            self.short.append(name) if low else self.short.remove(name)

    def do(self, v, *a):
        if v == "buy":
            self.n += 1
            i = self.items.setdefault(a[0], {"pieces": [], "min": 0, "profit": 0})
            i["pieces"] += [((self.n, 0), int(a[2]))] * int(a[1])      # its lot, what it cost
            self.watch(a[0])
            return f"entry {self.n}"
        if v in ("sell", "lose"):
            i, q = self.item(a[0]), int(a[1])
            if len(i["pieces"]) < q:
                raise No("stock")
            some = i["pieces"][:q] if v == "sell" else i["pieces"][-q:]
            cost = sum(c for _, c in some)
            if v == "sell" and int(a[2]) and cost > q * int(a[2]):
                raise No("loss")
            self.n += 1
            i["pieces"] = i["pieces"][q:] if v == "sell" else i["pieces"][:-q]
            i["profit"] -= cost
            if v == "sell":
                i["profit"] += q * int(a[2])
                self.sales[self.n] = {"item": a[0], "who": a[3], "price": int(a[2]), "sold": q, "pieces": some}
                self.buyers.setdefault(a[3], []).append(self.n)
            self.watch(a[0])
            return f"entry {self.n}, cost {cost}"
        if v in ("back", "sale"):
            s = self.sales.get(int(a[0]))
            if not s:
                raise No("entry")
            kept = sum(c for _, c in s["pieces"])
            if v == "sale":
                return f"{s['item']} to {s['who']}: {s['sold']} at {s['price']}, {s['sold'] - len(s['pieces'])} came back, cost {kept}"
            q, i = int(a[1]), self.items[s["item"]]
            if q > len(s["pieces"]):
                raise No("quantity")
            self.n += 1
            came = s["pieces"][::-1][:q]
            s["pieces"] = s["pieces"][:-q]
            lots = list(dict.fromkeys(lot for lot, _ in came))
            i["pieces"] += [((self.n, lots.index(lot)), c) for lot, c in came]
            cost = sum(c for _, c in came)
            i["profit"] -= q * s["price"] - cost
            self.watch(s["item"])
            return f"entry {self.n}, cost {cost}"
        if v == "min":
            self.item(a[0])["min"] = int(a[1])
            self.watch(a[0])
            return "ok"
        if v == "stock":
            its = self.item(a[0])["pieces"]
            return "\n".join(f"entry {lot[0]}: {sum(x == lot for x, _ in its)} at {next(c for x, c in its if x == lot)}" for lot in dict.fromkeys(x for x, _ in its)) or "nothing"
        if v == "profit":
            return str(self.item(a[0])["profit"])
        if v == "buyer":
            mine = [self.sales[n] for n in self.buyers.get(a[0], [])]
            return f"{len(mine)} sales, {sum(len(s['pieces']) * s['price'] for s in mine)} paid"
        if v == "top":
            rows = [(i["profit"], name) for name, i in self.items.items() if i["profit"] > 0]
            return "\n".join(f"{name} {p}" for p, name in sorted(rows, key=lambda x: x[0], reverse=True)[:int(a[0])]) or "nothing"
        if v == "short":
            return "\n".join(f"{n} {len(self.items[n]['pieces'])} of {self.items[n]['min']}" for n in self.short) or None
        return str(sum(sum(c for _, c in i["pieces"]) if v == "value" else i["profit"] for i in self.items.values()))


def returns(lines, files):
    n, z = digits(6), digits(6, 0)
    return talk(Shelf().do, {"buy": f"{NAME} {n} {z}", "sell": f"{NAME} {n} {z} {NAME}", "back": f"{n} {n}", "lose": f"{NAME} {n}", "min": f"{NAME} {z}", "stock": NAME, "sale": n, "profit": NAME, "buyer": NAME, "top": n, "short": "", "value": "", "total": ""}, lines), files


# --- credit -----------------------------------------------------------------------------------

class Bank(Ledger):
    def __init__(self):
        super().__init__()
        self.below = {}

    def copy(self):
        return copy.deepcopy(self)

    def free(self, name):
        return super().free(name) + self.below.get(name, 0)

    def do(self, line):
        v, *a = line.split(" ")
        if v == "show" or v == "table":
            raise No("unknown")
        if v in ("credit", "transfer", "capture") and not re.fullmatch({"credit": f"{NAME} {digits(12, 0)}", "transfer": f"{NAME} {NAME} {digits(12)}", "capture": f"{digits(12)}( {digits(12)})?"}[v], " ".join(a)):
            raise No("syntax")
        if v == "credit":
            if not self.find(a[0]):
                raise No("account")
            if super().free(a[0]) + int(a[1]) < 0:
                raise No("funds")
            self.below[a[0]] = int(a[1])
        elif v == "transfer" and a[0] != a[1] and self.find(a[0]) and self.find(a[1]):
            fee = -(-int(a[2]) // 100)
            if self.free(a[0]) < int(a[2]) + fee:
                raise No("funds")
            super().do(line)            # looks at the limit of the target
            self.find(a[0])[1] -= fee
        elif v == "capture" and len(a) == 2:
            h = next((h for h in self.live() if h[0] == int(a[0])), None)
            if not h:
                raise No("hold")
            if int(a[1]) > h[2]:
                raise No("funds")
            self.find(h[1])[1] -= int(a[1])
            h[2] -= int(a[1])
            h[4] = h[2] == 0
        else:
            said = super().do(line)
            if v == "close":
                self.below.pop(a[0], None)
            return said
        return "ok"


def credit(lines, files):
    bank, out, waiting = Bank(), [], None
    try:
        for line in lines:
            if waiting is not None:
                if line != "end":
                    waiting.append(line)
                    continue
                trial, said = bank.copy(), f"ok {len(waiting)}"
                for i, l in enumerate(waiting):
                    try:
                        trial.do(l)
                    except No as e:
                        said, trial = f"error: line {i + 1}: {e}", bank
                        break
                bank, waiting = trial, None
                out.append(said)
            elif line == "batch":
                waiting = []
            elif line == "table":
                out += bank.table()
            elif line == "show":
                out += [f"{n} {b}" for n, b, _ in bank.accounts if b < 0] + [f"{n} {b}" for n, b, _ in bank.accounts if b >= 0]
            else:
                trial = bank.copy()
                try:
                    said, bank = trial.do(line), trial
                except No as e:
                    said = f"error: {e}"
                out.append(said)
    except Skip:
        return None
    return "".join(x + "\n" for x in out + ["error: no end"] * (waiting is not None)), files


# --- daybook: one regular expression ------------------------------------------------------------

FIELD = r'(?: *"((?:[^"]|"")*)" *|([^,"]*))'


def daybook(lines, files):
    out, good, files = [], 0, {f: s.split("\n")[:-1] for f, s in files.items()}
    def one(line):
        if not re.fullmatch(f"{FIELD}(?:,{FIELD})*", line, re.S):
            raise No("quote")
        found, at = [], 0
        while at <= len(line):
            m = re.compile(FIELD + "(?:,|$)", re.S).match(line, at) if not line.endswith("\n") else None
            found.append(m[1].replace('""', '"') if m[1] is not None else m[2].strip(" "))
            at = m.end() + (m.end() == len(line) and m[0][-1:] != ",")
        if len(found) != 4:
            raise No("fields")
        who, item, n, date = found
        if not re.fullmatch("[a-z][a-z0-9-]{0,19}", who):
            raise No("customer")
        if not 0 < len(item) < 31:
            raise No("item")
        if not re.fullmatch("[0-9]{1,3}", n) or int(n) == 0:
            raise No("quantity")
        m = re.fullmatch(r"([0-9]{2})\.([0-9]{2})\.([0-9]{4})", date)
        iso = f"{m[3]}-{m[2]}-{m[1]}" if m else date
        try:
            if not re.fullmatch("[0-9]{4}-[0-9]{2}-[0-9]{2}", iso) or datetime.date.fromisoformat(iso).year < 2000:
                raise ValueError
        except ValueError:
            raise No("date")
        rows = files.setdefault(f"orders/{who}.txt", [])
        for i, row in enumerate(rows):
            if row[:11] == iso + " " and row[11:].partition(" ")[2] == item:
                total = int(row[11:].partition(" ")[0]) + int(n)
                if total > 999:
                    raise No("quantity")
                rows[i] = f"{iso} {total} {item}"
                return f"ok, now {total}"
        later = [i for i, row in enumerate(rows) if row[:10] > iso]
        rows[later[0] if later else len(rows):0] = [f"{iso} {int(n)} {item}"]
        return "ok"
    for line in lines:
        try:
            out.append(one(line))
            good += 1
        except No as e:
            out.append(f"error: {e}")
    out.append(f"{good} stored, {len(lines) - good} refused")
    return "".join(x + "\n" for x in out), {f: "".join(r + "\n" for r in rows) for f, rows in files.items() if rows}


# --- bills --------------------------------------------------------------------------------------

class Bills(Wholesale):
    def cost(self, o, *where):
        return sum((super(Bills, self).cost({**o, "pieces": [x for x in o["pieces"] if x["item"] == i]}, *where) for i in o["items"]), Decimal(0))

    def blocked(self, p):
        return p["limit"] is not None and self.owes(p) > p["limit"]

    def do(self, v, *a):
        if v == "send":
            o, some = self.pieces(a, v)
            for x in some:
                x["where"] = "sent"
            bad = self.blocked(o["who"])
            for x in some:
                x["where"] = "here"
            if bad:
                raise No("limit")
        if v == "drop" and len(a) == 2:
            if not 1 <= int(a[0]) <= len(self.orders):
                raise No("order")
            o = self.orders[int(a[0]) - 1]
            if a[1] not in o["items"]:
                raise No("item")
            some = [x for x in o["pieces"] if x["item"] == a[1] and x["where"] == "here"]
            if not some:
                raise No("sent")
            for x in some:
                x["where"] = "dropped"
            return f"{len(some)} dropped"
        if v == "open":
            rows = (super().do(v) or "").split("\n")
            return "\n".join(r for r in rows if r and not self.blocked(self.orders[int(r.split(" ")[0]) - 1]["who"])) or None
        said = super().do(v, *a)
        return f"owes {self.owes(self.who(a[0])):.2f}" if v == "pay" else said


def bills(lines, files):
    n, money = digits(6), r"[0-9]{1,6}\.[0-9]{2}"
    two = r"(?=[0-9]{1,6} )0*(?:[2-9]|[1-9][0-9]+)"
    return talk(Bills().do, {"item": f"{NAME} {money}", "offer": f"{NAME} {two} {money}", "rebate": f"{NAME} (?=[0-9]{{1,6}}$)0*(?:[0-9]{{1,2}}|100)", "limit": f"{NAME} {money}", "pay": f"{NAME} {money}", "order": f"{NAME}(?: {NAME} {n})+",
                             "send": f"{n}(?: {NAME})? {n}", "back": f"{n}(?: {NAME})? {n}", "drop": f"{n}(?: {NAME})?", "merge": f"{NAME} {NAME}", "show": n, "open": "", "account": NAME, "customers": "", "sales": NAME}, lines), files


# --- rooms: minute by minute ----------------------------------------------------------------------

class House:
    def __init__(self):
        self.rooms, self.books, self.n = {}, {}, 0

    def minutes(self, day, a, b):
        a, b = (int(t[:2]) * 60 + int(t[3:]) for t in (a, b))
        if a >= b:
            raise No("time")
        return int(day), a, b

    def can(self, room, when, who, but=None):
        day, a, b = when
        for n, x in self.books.items():
            if x["room"] == room and n != but and x["when"][0] == day:
                gap = 0 if x["who"] == who else 15
                if set(range(a, b)) & set(range(x["when"][1] - gap, x["when"][2] + gap)):
                    return False
        return True

    def price(self, room, when):
        day, a, b = when
        total = Fraction(0)
        for start in range(a, b, 30):
            total += Fraction(self.rooms[room][1]) * (Fraction(3, 2) if start >= 1080 or (day - 1) % 7 >= 5 else 1)
        return int(total) + (total != int(total))

    def do(self, v, *a):
        euros = lambda c: f"{Decimal(c) / 100:.2f}"
        clock = lambda m: f"{m // 60:02}:{m % 60:02}"
        if v == "room":
            if a[0] in self.rooms:
                raise No("exists")
            self.rooms[a[0]] = int(a[1]), int(a[2])
            return "ok"
        if v in ("book", "find"):
            when = self.minutes(*a[2:])
            if v == "book":
                room = a[1]
                if room not in self.rooms:
                    raise No("room")
                if not self.can(room, when, a[0]):
                    raise No("taken")
            else:
                good = [(seats, rate, i, r) for i, (r, (seats, rate)) in enumerate(self.rooms.items()) if seats >= int(a[1]) and self.can(r, when, a[0])]
                if not good:
                    raise No("none")
                room = min(good)[3]
            self.n += 1
            self.books[self.n] = {"who": a[0], "room": room, "when": when, "price": self.price(room, when)}
            return f"booking {self.n}: {room}, {euros(self.books[self.n]['price'])}"
        if v in ("move", "cancel", "show"):
            when = self.minutes(*a[1:]) if v == "move" else None
            n = int(a[0])
            if n not in self.books:
                raise No("booking")
            x = self.books[n]
            if v == "cancel":
                del self.books[n]
                return "ok"
            if v == "show":
                return f"{x['who']} in {x['room']}, day {x['when'][0]} {clock(x['when'][1])}-{clock(x['when'][2])}, {euros(x['price'])}"
            if not self.can(x["room"], when, x["who"], n):
                raise No("taken")
            x.update(when=when, price=max(x["price"], self.price(x["room"], when)))
            return f"booking {n}: {x['room']}, {euros(x['price'])}"
        if v == "day":
            rows = sorted((x["when"][1], n) for n, x in self.books.items() if x["when"][0] == int(a[0]))
            return "\n".join(f"{clock(s)}-{clock(self.books[n]['when'][2])} {self.books[n]['room']} {self.books[n]['who']} ({n})" for s, n in rows) or "nothing"
        if v == "free":
            when = self.minutes(*a[:3])
            if not re.fullmatch(digits(5), a[3]):
                raise No("syntax")
            return "\n".join(f"{r} {seats}" for r, (seats, _) in self.rooms.items() if seats >= int(a[3]) and self.can(r, when, None)) or "none"
        if v == "bill":
            mine = [x["price"] for x in self.books.values() if x["who"] == a[0]]
            return f"{len(mine)} bookings, {euros(sum(mine))}"
        rows = [(r, [x for x in self.books.values() if x["room"] == r]) for r in self.rooms]
        return "\n".join(f"{r}: {sum(x['when'][2] - x['when'][1] for x in xs)} minutes, {euros(sum(x['price'] for x in xs))}" for r, xs in rows) or None


def rooms(lines, files):
    n, t = digits(5), r"(?:(?:[01][0-9]|2[0-3]):[0-5][0-9]|24:00)"
    return talk(House().do, {"room": f"{NAME} {n} {n}", "book": f"{NAME} {NAME} {n} {t} {t}", "find": f"{NAME} {n} {n} {t} {t}", "move": f"{n} {n} {t} {t}", "cancel": n, "show": n, "day": n, "free": f"{n} {t} {t} {ANY}", "bill": NAME, "usage": ""}, lines), files


# --- league: everything from the list of matches ----------------------------------------------------

class Cup:
    def __init__(self):
        self.teams, self.games, self.minus = [], [], []

    def tally(self, team, games):
        rows = [(h, a) if t == team else (a, h) for t, u, h, a in games if team in (t, u)]
        w, d, l = (sum(f(x, y) for x, y in rows) for f in (int.__gt__, int.__eq__, int.__lt__))
        return w, d, l, sum(x for x, _ in rows), sum(y for _, y in rows)

    def points(self, t):
        w, d, *_ = self.tally(t, self.games)
        return w * 3 + d - sum(n for x, n in self.minus if x == t)

    def table(self):
        rows = []
        for t in self.teams:
            level = [u for u in self.teams if self.points(u) == self.points(t)]
            w, d, _, f, g = self.tally(t, [x for x in self.games if x[0] in level and x[1] in level])
            *_, F, G = self.tally(t, self.games)
            rows.append(((self.points(t), 3 * w + d, f - g, F - G, F), t))
        return [(1 + sum(k > key for k, _ in rows), t) for key, t in sorted(rows, key=lambda r: (tuple(-x for x in r[0]), r[1]))]

    def do(self, v, *a):
        for t in a[:2 if v in ("result", "remove", "match") else 1 if v in ("minus", "form", "team-info") else 0]:
            if t not in self.teams:
                raise No("team")
        at = next((i for i, g in enumerate(self.games) if g[:2] == list(a[:2])), None)
        if v == "team":
            if a[0] in self.teams:
                raise No("exists")
            self.teams.append(a[0])
        elif v == "result":
            if a[0] == a[1]:
                raise No("same")
            game = [a[0], a[1], *map(int, a[2].split(":"))]
            if at is not None:
                self.games[at] = game
                return "corrected"
            self.games.append(game)
        elif v == "minus":
            self.minus.append((a[0], int(a[1])))
        elif v in ("remove", "match"):
            if at is None:
                raise No("match")
            if v == "match":
                return "{0} {2}:{3} {1}".format(*self.games[at])
            del self.games[at]
        elif v == "form":
            return "".join("W" if (h - g) * (1 if t == a[0] else -1) > 0 else "D" if h == g else "L" for t, u, h, g in [x for x in self.games if a[0] in x[:2]][-5:]) or "none"
        elif v == "table":
            return "\n".join("{}. {} {} {}-{}-{} {}:{} {}".format(rank, t, sum(self.tally(t, self.games)[:3]), *self.tally(t, self.games), self.points(t)) for rank, t in self.table()) or None
        elif v == "team-info":
            w = lambda i: "{}-{}-{} {}:{}".format(*self.tally(a[0], [g for g in self.games if g[i] == a[0]]))
            return f"{a[0]}: place {dict((t, r) for r, t in self.table())[a[0]]} of {len(self.teams)}, {self.points(a[0])} points\nhome {w(0)}\naway {w(1)}"
        elif v == "best":
            rows = sorted((-self.tally(t, self.games)[3], t) for t in self.teams)[:int(a[0])]
            return "\n".join(f"{t} {-n}" for n, t in rows if n) or "none"
        elif v == "open":
            left = [(t, 2 * len(self.teams) - 2 - sum(t in g[:2] for g in self.games)) for t in self.teams]
            return "\n".join(f"{t} {n}" for t, n in left if n) or "none"
        else:
            every = sorted((self.points(t) for t in self.teams), reverse=True)
            first = [t for _, t in self.table() if self.points(t) == every[0]]
            return "none" if not every else f"{first[0]} by {every[0] - every[1]}" if len(first) == 1 and len(every) > 1 else " ".join(first)
        return "ok"


def league(lines, files):
    n = "[0-9]{1,2}"
    return talk(Cup().do, {"team": NAME, "result": f"{NAME} {NAME} {n}:{n}", "remove": f"{NAME} {NAME}", "minus": f"{NAME} {digits(2)}", "table": "", "form": NAME, "team-info": NAME, "match": f"{NAME} {NAME}", "best": digits(2), "open": "", "leader": ""}, lines), files


# --- sheet: Python works out the formulas; its `**` binds as the new `^` has to ------------------------

class V:
    """A number, a text, or an error (a text that begins with #)."""
    def __init__(self, x):
        self.x = x

    def both(self, other, f):
        for v in (self.x, other.x):
            if isinstance(v, str) and v[:1] == "#":
                return V(v)
        return V("#value") if isinstance(self.x, str) or isinstance(other.x, str) else V(f(self.x, other.x))

    __add__ = lambda a, b: a.both(b, lambda x, y: x + y)
    __sub__ = lambda a, b: a.both(b, lambda x, y: x - y)
    __mul__ = lambda a, b: a.both(b, lambda x, y: x * y)
    __truediv__ = lambda a, b: a.both(b, lambda x, y: "#div" if y == 0 else x / y)
    __neg__ = lambda a: a.both(V(Fraction(0)), lambda x, _: -x)

    def __pow__(a, b):
        def f(x, y):
            if y != int(y) or not -20 <= y <= 20 or not -1000 <= x <= 1000:
                return "#value"
            return "#div" if x == 0 and y < 0 else Fraction(x) ** int(y)
        return a.both(b, f)


REF = r"(\$?)([A-Z])(\$?)([1-9][0-9]?)(?![A-Za-z0-9_])"


class Grid:
    def __init__(self):
        self.text = {}

    def python(self, text):
        """The formula as Python writes it, or an error."""
        t = text.replace(" ", "")
        if re.search(r"\*\*|//|[^-+*/^(),:$.A-Za-z0-9]|(?:^|[-+*/^(,])\+", t):
            raise No("formula")
        t = re.sub(rf"(?<=[(,]){REF}:{REF}(?=[,)])", r"area('\2\4','\6\8')", t)
        t = re.sub(rf"(?<!['\w]){REF}", r"at('\2\4')", t)
        t = re.sub(r"(?<!['\w.])([0-9]+(?:\.[0-9]+)?)(?![\w.'])", r"n('\1')", t)
        t = re.sub(r"\b(sum|min|max|avg|count)\(", r"f_\1(", t).replace("^", "**")
        try:
            tree = ast.parse(t, mode="eval")
        except (SyntaxError, ValueError):
            raise No("formula")
        for x in ast.walk(tree):
            if isinstance(x, (ast.Tuple, ast.Attribute, ast.keyword, ast.Starred)) or isinstance(x, ast.Constant) and not isinstance(x.value, str) or isinstance(x, ast.Name) and x.id not in ("area", "at", "n", "f_sum", "f_min", "f_max", "f_avg", "f_count"):
                raise No("formula")
            if isinstance(x, ast.Call) and (not isinstance(x.func, ast.Name) or not x.args) or isinstance(x, (ast.Expression, ast.BinOp, ast.UnaryOp)) and any(isinstance(y, ast.Name) or isinstance(y, ast.Call) and isinstance(y.func, ast.Name) and y.func.id == "area" for y in ast.iter_child_nodes(x)):
                raise No("formula")
        return compile(tree, "formula", "eval")

    def at(self, name, above=()):
        if name in above:
            return V("#loop")
        t = self.text.get(name, "0")
        if not t.startswith("="):
            return V(Fraction(t) if re.fullmatch(r"-?[0-9]+(\.[0-9]+)?", t) else t)
        here = (*above, name)
        def f(name):
            def g(*args):
                xs = []
                for a in args:
                    for v in [x.x for x in a if x] if isinstance(a, list) else [a.x]:
                        if isinstance(v, str) and v[:1] == "#":
                            return V(v)
                        if not isinstance(v, str):
                            xs.append(v)
                        elif not isinstance(a, list):
                            return V("#value")
                if name == "avg":
                    return V(sum(xs) / len(xs) if xs else "#div")
                return V(Fraction(len(xs) if name == "count" else sum(xs) if name == "sum" else (min if name == "min" else max)(xs or [0])))
            return g
        def area(a, b):
            cs, rs = sorted((a[0], b[0])), sorted((int(a[1:]), int(b[1:])))
            names = [f"{chr(c)}{r}" for r in range(rs[0], rs[1] + 1) for c in range(ord(cs[0]), ord(cs[1]) + 1)]
            return [self.at(x, here) if x in self.text else None for x in names]
        return eval(self.python(t[1:]), {"__builtins__": {}, "n": lambda s: V(Fraction(s)), "at": lambda c: self.at(c, here), "area": area, **{f"f_{k}": f(k) for k in ("sum", "min", "max", "avg", "count")}})

    def shown(self, name):
        x = self.at(name).x
        if isinstance(x, str):
            return x
        cents = (200 * abs(x.numerator) + x.denominator) // (2 * x.denominator)
        s = f"{Decimal(cents) / 100:.2f}"
        return ("-" if x < 0 and cents else "") + re.sub(r"\.?0+$", "", s)

    def do(self, line):
        verb, *w = line.split(" ", 2) if line.startswith("set ") else line.split(" ")
        if verb not in ("set", "clear", "copy", "get", "text", "show", "users"):
            raise No("unknown")
        if len(w) != {"set": 2, "copy": 2, "show": 0}.get(verb, 1) or "" in w:
            raise No("syntax")
        for c in w[:1 if verb == "set" else 2]:
            if not re.fullmatch("[A-Z][1-9][0-9]?", c):
                raise No("cell")
        if verb == "set":
            if w[1].startswith("="):
                self.python(w[1][1:])
            self.text[w[0]] = w[1]
        elif verb == "clear":
            self.text.pop(w[0], None)
        elif verb == "copy":
            t = self.text.get(w[0])
            if t is None:
                self.text.pop(w[1], None)
                return "ok"
            if t.startswith("="):
                right, down, parts, out = ord(w[1][0]) - ord(w[0][0]), int(w[1][1:]) - int(w[0][1:]), re.split(REF, t), ""
                for i in range(0, len(parts) - 1, 5):
                    pre, a, c, b, r = parts[i:i + 5]
                    c, r = c if a else chr(ord(c) + right), int(r) if b else int(r) + down
                    if not "A" <= c <= "Z" or not 0 < r < 100:
                        raise No("copy")
                    out += f"{pre}{a}{c}{b}{r}"
                t = out + parts[-1]
            self.text[w[1]] = t
        elif verb == "get":
            return self.shown(w[0])
        elif verb == "text":
            return self.text.get(w[0], "nothing")
        elif verb == "users":
            def names(t):
                for a in re.finditer(rf"{REF}:{REF}", t):
                    if a[2] <= w[0][0] <= a[6] or a[6] <= w[0][0] <= a[2]:
                        if min(int(a[4]), int(a[8])) <= int(w[0][1:]) <= max(int(a[4]), int(a[8])):
                            return True
                return w[0] in [m[2] + m[4] for m in re.finditer(REF, t)]
            return " ".join(sorted((c for c, t in self.text.items() if t.startswith("=") and names(t.replace(" ", ""))), key=lambda c: (int(c[1:]), c[0]))) or "none"
        else:
            return "\n".join(f"{c} {self.shown(c)}" for c in sorted(self.text, key=lambda c: (int(c[1:]), c[0]))) or "nothing"
        return "ok"


def sheet(lines, files):
    grid, out = Grid(), []
    for line in lines:
        try:
            out.append(grid.do(line))
        except No as e:
            out.append(f"error: {e}")
    return "".join(x + "\n" for x in out), files


# --- query: SQLite knows what an unknown value is ---------------------------------------------------------

class Base:
    """A table is a table of SQLite: for each column what is written there, and its value (NULL, a number or a text)."""

    def __init__(self, files):
        self.db, self.names, self.n = sqlite3.connect(":memory:"), {}, 0
        self.files = {f: s.split("\n") for f, s in files.items()}

    def new(self, columns, rows):
        self.n += 1
        self.db.execute(f"create table t{self.n} (place integer primary key{''.join(f', w{i}, v{i}' for i in range(len(columns)))})")
        value = lambda s: None if s == "" else int(s) if re.fullmatch("-?[0-9]+", s) else s
        for r in rows:
            self.db.execute(f"insert into t{self.n} values (null{', ?, ?' * len(columns)})", [x for s in r for x in (s, value(s))])
        return self.n, columns

    def rows(self, t, rest="order by place", args=()):
        n, columns = t
        return [list(r) for r in self.db.execute(f"select {', '.join(f'w{i}' for i in range(len(columns)))} from t{n} {rest}", args)]

    def column(self, t, name):
        if name not in t[1]:
            raise No("column")
        return t[1].index(name)

    def file(self, name):
        if not re.fullmatch("[A-Za-z0-9-]+", name) or name.strip("-") == "":
            raise No("name")
        return f"data/{name}.csv"

    def sum(self, t, i, rest="", args=()):
        kinds = {k for k, in self.db.execute(f"select typeof(v{i}) from t{t[0]} {rest}", args)}
        if "text" in kinds:
            raise No("number")
        return self.db.execute(f"select coalesce(sum(v{i}), 0) from t{t[0]} {rest}", args).fetchone()[0]

    def make(self, verb, w):
        get = lambda name: self.names[name] if name in self.names else self.no("table")
        if verb == "load" and len(w) == 1:
            f = self.file(w[0])
            if f not in self.files:
                raise No("file")
            columns, *rows = [l.split(",") for l in self.files[f][:-1]]
            if any(len(r) != len(columns) for r in rows):
                raise No("rows")
            return self.new(columns, rows)
        if verb == "where" and len(w) == 4:
            t = get(w[0])
            i = self.column(t, w[1])
            if not self.rows(t):
                return self.new(t[1], [])
            if w[2] not in ("=", "!=", "<", ">", "<=", ">="):
                raise No("operator")
            value = int(w[3]) if re.fullmatch("-?[0-9]+", w[3]) else w[3]
            return self.new(t[1], self.rows(t, f"where v{i} {w[2]} ? order by place", (value,)))
        if verb == "order" and (len(w) == 2 or len(w) == 3 and w[2] == "down"):
            t = get(w[0])
            i = self.column(t, w[1])
            return self.new(t[1], self.rows(t, f"order by v{i} is null, v{i} {'desc' if len(w) == 3 else 'asc'}, place"))
        if verb == "pick" and len(w) > 1 and len(set(w[1:])) == len(w[1:]):
            t = get(w[0])
            places = [self.column(t, c) for c in w[1:]]
            return self.new(w[1:], [[r[i] for i in places] for r in self.rows(t)])
        if verb == "join" and len(w) == 3:
            a, b = get(w[0]), get(w[1])
            i, j = self.column(a, w[2]), self.column(b, w[2])
            rest = [k for k in range(len(b[1])) if k != j]
            if {b[1][k] for k in rest} & set(a[1]):
                raise No("twice")
            what = [f"a.w{k}" for k in range(len(a[1]))] + [f"coalesce(b.w{k}, '')" for k in rest]
            return self.new(a[1] + [b[1][k] for k in rest], list(self.db.execute(f"select {', '.join(what)} from t{a[0]} a left join t{b[0]} b on a.v{i} = b.v{j} order by a.place, b.place")))
        if verb == "unique" and len(w) == 1:
            t = get(w[0])
            return self.new(t[1], self.rows(t, f"group by {', '.join(f'w{i}' for i in range(len(t[1])))} order by min(place)"))
        if verb == "group" and len(w) == 3:
            t = get(w[0])
            i, j = self.column(t, w[1]), self.column(t, w[2])
            groups = self.db.execute(f"select v{i}, count(*), min(place) from t{t[0]} group by v{i} order by v{i} is null, v{i}").fetchall()
            word = lambda place: self.db.execute(f"select w{i} from t{t[0]} where place = ?", (place,)).fetchone()[0]
            return self.new([w[1], "rows", "sum"], [[word(p), str(n), str(self.sum(t, j, f"where v{i} is ?", (v,)))] for v, n, p in groups])
        raise No("syntax")

    def no(self, why):
        raise No(why)

    def do(self, line):
        w = line.split(" ")
        if "" in w:
            raise No("syntax")
        if len(w) > 2 and w[1] == "=":
            self.names[w[0]] = self.make(w[2], w[3:])
            return f"{len(self.rows(self.names[w[0]]))} rows"
        if len(w) != {"print": 2, "save": 3, "sum": 3, "top": 3}.get(w[0]):
            raise No("syntax")
        t = self.names[w[1]] if w[1] in self.names else self.no("table")
        if w[0] == "print":
            return "\n".join(" | ".join(r) for r in [t[1], *self.rows(t)])
        if w[0] == "save":
            self.files[self.file(w[2])] = [",".join(r) for r in [t[1], *self.rows(t)]] + [""]
            return "ok"
        i = self.column(t, w[2])
        if w[0] == "sum":
            return str(self.sum(t, i))
        rows = self.rows(t, f"where v{i} is not null order by v{i} desc, place limit 1")
        return " | ".join(rows[0]) if rows else "nothing"


def query(lines, files):
    base, out = Base(files), []
    for line in lines:
        try:
            out.append(base.do(line))
        except No as e:
            out.append(f"error: {e}")
    return "".join(x + "\n" for x in out), {f: "\n".join(s) for f, s in base.files.items()}


# --- wrap: letter by letter ----------------------------------------------------------------------------------

def wrap(lines, files):
    ask = lines[-1] if lines and lines[-1] in (".contents", ".count", ".links") else None
    blocks, width, last, plain = [], 60, None, False
    for line in lines[:-1] if ask else lines:
        item = re.fullmatch("( *)(-|[0-9]{1,3}\\.) +([^ ].*)", line)
        if plain:
            if line == "```":
                plain, last = False, None
            else:
                blocks[-1]["raw"].append(line)
        elif line == "```":
            blocks.append({"kind": "plain", "raw": [], "width": width})
            plain, last = True, None
        elif not line.strip(" "):
            last = None
        elif re.fullmatch(r"\.width [2-9][0-9]", line):
            width, last = int(line[-2:]), None
        elif line[:2] == "# ":
            blocks.append({"kind": "title", "raw": [line[2:]], "width": width})
            last = None
        elif item:
            deepest = min(4, blocks[-1]["level"] + 1) if blocks and blocks[-1]["kind"] == "item" else 0
            blocks.append({"kind": "item", "raw": [item[3]], "width": width, "level": min(deepest, len(item[1]) // 2), "mark": item[2]})
            last = "item"
        elif line == ">" or line[:2] == "> ":
            if last != "quote":
                blocks.append({"kind": "quote", "raw": [], "width": width})
            blocks[-1]["raw"].append(line[2:])
            last = "quote"
        elif last in ("text", "item"):
            blocks[-1]["raw"].append(line)
        else:
            blocks.append({"kind": "text", "raw": [line], "width": width})
            last = "text"
    said = lambda b: " ".join(b["raw"]).split(" ")
    count = lambda b: len([w for w in said(b) if w])
    if ask == ".count":
        kinds = [b["kind"] for b in blocks]
        return (", ".join(f"{kinds.count(k)} {k}" for k in sorted(set(kinds), key=kinds.index)) or "nothing") + "\n", files
    if ask == ".contents":
        rows = []
        for i, b in enumerate(blocks):
            if b["kind"] == "title":
                end = next((j for j in range(i + 1, len(blocks)) if blocks[j]["kind"] == "title"), len(blocks))
                rows.append(f"{' '.join(w for w in said(b) if w)}: {sum(count(x) for x in blocks[i + 1:end] if x['kind'] != 'plain')} words")
        return "\n".join(rows or ["no titles"]) + "\n", files
    if ask == ".links":
        found = [re.sub(r"[.,;:!?)]+$", "", w).lstrip("(") for b in blocks if b["kind"] != "plain" for w in said(b) if re.match(r"\(?https?://", w)]
        return "\n".join(sorted(set(found), key=found.index) or ["no links"]) + "\n", files
    # The numbers: for each item, look back for the one before it in its list.
    for i, b in enumerate(blocks):
        if b["kind"] == "item" and b["mark"] != "-":
            b["list"], b["number"] = i, int(b["mark"][:-1])
            for x in blocks[:i][::-1]:
                if x["kind"] != "item" or x["level"] < b["level"]:
                    break
                if x["level"] == b["level"]:
                    if x["mark"] != "-":
                        b["list"], b["number"] = x["list"], x["number"] + 1
                    break
    def put(text, width, first, rest):
        """Takes the letters one by one."""
        rows, row, started = [], first, False
        for w in [w for w in text.split(" ") if w]:
            if started and len(row) + 1 + len(w) <= width:
                row += " "
            elif started:
                rows.append(row)
                row = rest
            started = True
            for c in w:
                if len(row) == width:
                    rows.append(row)
                    row = rest
                row += c
        return rows + [row]
    out = []
    for i, b in enumerate(blocks):
        if i and not (b["kind"] == "item" and blocks[i - 1]["kind"] == "item"):
            out.append("")
        text = " ".join(b["raw"])
        if b["kind"] == "plain":
            out += b["raw"]
        elif b["kind"] == "title":
            rows = put(text.upper(), b["width"], "", "")
            out += rows + ["=" * len(max(rows, key=len))]
        elif b["kind"] == "item":
            mark = b["mark"]
            if mark != "-":
                widest = max(len(str(x["number"])) for x in blocks if x.get("list") == b["list"])
                mark = f"{b['number']:{widest}}."
            head = "  " * b["level"] + mark + " "
            out += put(text, b["width"], head, " " * len(head))
        elif b["kind"] == "quote":
            parts = [p for p in re.split("\0+", "\1".join(x if x.strip(" ") else "\0" for x in b["raw"]).replace("\1\0", "\0").replace("\0\1", "\0")) if p]
            rows = [put(p.replace("\1", " "), b["width"], "> ", "> ") for p in parts or [""]]
            out += [r for k, x in enumerate(rows) for r in ([">"] if k else []) + x]
        else:
            out += put(text, b["width"], "", "")
    return "".join(r + "\n" for r in out), files


MODELS = {f.__name__: f for f in (returns, credit, daybook, bills, rooms, league, sheet, query, wrap)}
