"""The hidden tests of the twelve tasks. Agents never see this file. Those of desk, leases and orders are the ones of
v2. For the others, the answers here are written by hand, or come from models.py (`random`), or from the program as
it was (`what there was before`). None comes from a reference solution."""
import functools, os, random, sys

HERE = os.path.dirname(os.path.abspath(__file__))
V2 = os.path.join(os.path.dirname(HERE), "v2")
sys.path.append(V2)
import hidden as v2
from hidden import Case, files, run, talk

import gen
from models import MODELS

OLD = ("desk", "leases", "orders")
STAYS = "Everything else stays as it is today"


def case(name, cites, *steps):
    return Case(name, "neutral", cites, list(steps))


def on(before, *steps):
    return [("write", before), *steps]


def randoms(task, cites, n=6):
    """Inputs of a good size on which the program as it was is wrong, with the answers of the second implementation."""
    out, seed = [], 100_000
    start = program_folder(task)
    while len(out) < n:
        seed += 1
        lines, before = gen.GEN[task](random.Random(seed))
        want = MODELS[task](lines, dict(before)) if len(lines) >= 12 else None
        if want and gen.did(start, lines, before)[1:] != want:
            steps = [("write", before)] * bool(before) + [run("".join(l + "\n" for l in lines), want[0])] + [("files", want[1])] * bool(before)
            out.append(case(f"random {seed - 100_000}", cites, *steps))
    return out


def steady(task, cites=STAYS, n=6):
    """Inputs on which nothing may change: the program as it was and the second implementation say the same."""
    out, seed, start = [], 200_000, program_folder(task)
    while len(out) < n and seed < 203_000:
        seed += 1
        lines, have = gen.GEN[task](random.Random(seed))
        if len(lines) < 7:
            continue
        want = MODELS[task](lines, dict(have))
        if want and gen.did(start, lines, have)[1:] == want:
            steps = [("write", have)] * bool(have) + [run("".join(l + "\n" for l in lines), want[0])] + [("files", want[1])] * bool(have)
            out.append(case(f"nothing changes {seed - 200_000}", cites, *steps))
    return out


@functools.lru_cache(None)
def program_folder(task):
    import tempfile
    d = tempfile.mkdtemp(prefix="ab-start-")
    for f, s in gen.program(task, False).items():
        open(f"{d}/{f}", "w").write(s)
    import atexit, shutil
    atexit.register(shutil.rmtree, d, True)
    return d


def before(task, text, have=None):
    """What the program answers today, where nothing changes."""
    end, out, left = gen.did(program_folder(task), text.split("\n")[:-1], have or {})
    assert end == 0
    return case("what there was before", STAYS, *([("write", have)] if have else []), run(text, out), *([("files", left)] if have else []))


ok = "ok"


def returns():
    lots = "They become new lots, the newest that there are, with the number of this entry."
    order = "It's one lot for each lot that they were taken from, with the same cost, in the order in which the pieces come back."
    loss = "`sell` is refused with `error: loss` if the pieces cost more than the buyer pays for them."
    short = "An item of which no piece is left is always short, even if its minimum is 0."
    two = [("buy nut 5 10", "entry 1"), ("buy nut 5 20", "entry 2")]
    return [
        case("lose takes the newest", "`lose` takes the pieces from the newest lots first.", talk(*two, ("lose nut 6", "entry 3, cost 110"), ("stock nut", "entry 1: 4 at 10"), ("profit nut", "-110"), ("sell nut 1 50 ann", "entry 4, cost 10"))),
        case("returned pieces are a new lot", lots, talk(*two, ("sell nut 3 20 ann", "entry 3, cost 30"), ("back 3 2", "entry 4, cost 20"), ("stock nut", "entry 1: 2 at 10\nentry 2: 5 at 20\nentry 4: 2 at 10"), ("sale 3", "nut to ann: 3 at 20, 2 came back, cost 10"), ("lose nut 1", "entry 5, cost 10"), ("stock nut", "entry 1: 2 at 10\nentry 2: 5 at 20\nentry 4: 1 at 10"))),
        case("one lot for each old lot", order, talk(*two, ("sell nut 8 30 ann", "entry 3, cost 110"), ("back 3 5", "entry 4, cost 80"), ("stock nut", "entry 2: 2 at 20\nentry 4: 3 at 20\nentry 4: 2 at 10"), ("back 3 3", "entry 5, cost 30"), ("lose nut 4", "entry 6, cost 40"), ("stock nut", "entry 2: 2 at 20\nentry 4: 3 at 20\nentry 4: 1 at 10"))),
        case("the same cost, two lots", order, talk(("buy nut 1 5", "entry 1"), ("buy nut 1 5", "entry 2"), ("sell nut 2 5 ann", "entry 3, cost 10"), ("back 3 2", "entry 4, cost 10"), ("stock nut", "entry 4: 1 at 5\nentry 4: 1 at 5"))),
        case("sold again", lots, talk(("buy nut 2 5", "entry 1"), ("sell nut 2 9 ann", "entry 2, cost 10"), ("back 2 1", "entry 3, cost 5"), ("sell nut 1 9 bo", "entry 4, cost 5"), ("back 4 1", "entry 5, cost 5"), ("stock nut", "entry 5: 1 at 5"), ("back 2 1", "entry 6, cost 5"), ("stock nut", "entry 5: 1 at 5\nentry 6: 1 at 5"), ("total", "0"), ("value", "10"))),
        case("no loss", loss, talk(*two, ("sell nut 6 11 ann", "error: loss"), ("buyer ann", "0 sales, 0 paid"), ("stock nut", "entry 1: 5 at 10\nentry 2: 5 at 20"), ("sell nut 5 9 ann", "error: loss"), ("sell nut 11 1 ann", "error: stock"), ("sell nut 5 10 ann", "entry 3, cost 50"), ("sell nut 2 0 bo", "entry 4, cost 40"), ("profit nut", "-40"))),
        case("nothing left is short", short, talk(*two, ("short", None), ("sell nut 10 20 ann", "entry 3, cost 150"), ("short", "nut 0 of 0"), ("min nut 0", ok), ("short", "nut 0 of 0"), ("back 3 1", "entry 4, cost 20"), ("short", None), ("min nut 1", ok), ("short", None), ("lose nut 1", "entry 5, cost 20"), ("short", "nut 0 of 1"))),
        case("top", "`top` shows only items with a profit above 0. If there's none, the answer is `nothing`.", talk(("top 3", "nothing"), ("buy a 1 1", "entry 1"), ("buy b 2 1", "entry 2"), ("buy c 1 1", "entry 3"), ("top 3", "nothing"), ("sell b 1 3 x", "entry 4, cost 1"), ("sell c 1 3 x", "entry 5, cost 1"), ("lose a 1", "entry 6, cost 1"), ("top 3", "b 2\nc 2"), ("top 1", "b 2"))),
        case("a loss of one", loss, talk(("buy nut 2 3", "entry 1"), ("sell nut 1 1 ann", "error: loss"), ("sell nut 1 3 ann", "entry 2, cost 3"), ("sell nut 1 4 bo", "entry 3, cost 3"), ("top 2", "nut 1"), ("buyer ann", "1 sales, 3 paid"), ("back 2 1", "entry 4, cost 3"), ("buyer ann", "1 sales, 0 paid"))),
        case("part of a sale comes back", STAYS, talk(("buy nut 9 1", "entry 1"), ("sell nut 6 5 ann", "entry 2, cost 6"), ("back 2 4", "entry 3, cost 4"), ("buyer ann", "1 sales, 10 paid"), ("profit nut", "8"))),
        before("returns", "buy nut 3 4\nbuy pin 2 0\nsell nut 2 4 ann\nsell nut 2 9 bo\nback 9 1\nback 3 3\nmin nut 5\nshort\nmin nut 0\nsale 3\nsale 1\nstock zz\nstock nut\nsell nut\nbuy nut 0 1\nbuy nut 1 x\nvalue\ntotal\nbuyer ann\ntop 0\nfly\n"),
        *randoms("returns", "Some commands have to work in another way:"),
        *steady("returns"),
    ]


def credit():
    free = "The free money of an account is now its balance and its credit together, minus its live holds."
    fee = "A `transfer` to another account now has a fee, which the source pays on top: 1 for each 100 that are begun, so 1 for an amount of 100 and 2 for 101."
    part = "The rest of the hold stays live, with the same ID and until the same time; if nothing is left, the hold ends."
    start = [("open ann", ok), ("open bo", ok), ("deposit ann 500", ok)]
    return [
        case("below zero", "`credit NAME N` lets the balance of an account go down to N below zero, and answers `ok`.", talk(*start, ("credit bo 50", ok), ("transfer bo ann 50", "error: funds"), ("transfer bo ann 49", ok), ("table", "ann 549 549\nbo  -50 0"), ("transfer bo ann 1", "error: funds"), ("close bo", "error: funds"), ("deposit bo 50", ok), ("close bo", ok), ("open bo", ok), ("transfer bo ann 1", "error: funds"))),
        case("a new credit", "If the free money would be below 0 with the new credit, the answer is `error: funds`, and the credit stays as it was.", talk(*start, ("credit bo 100", ok), ("hold bo 60 9", "hold 1"), ("table", "ann 500 500\nbo  0 40"), ("credit bo 59", "error: funds"), ("table", "ann 500 500\nbo  0 40"), ("credit bo 60", ok), ("table", "ann 500 500\nbo  0 0"), ("release 1", ok), ("credit bo 0", ok), ("table", "ann 500 500\nbo  0 0"), ("credit cy 1", "error: account"), ("credit ann x", "error: syntax"), ("credit ann", "error: syntax"))),
        case("the fee", fee, talk(*start, ("transfer ann bo 100", ok), ("show", "ann 399\nbo 100"), ("transfer ann bo 101", ok), ("show", "ann 296\nbo 201"), ("transfer ann bo 294", "error: funds"), ("transfer ann bo 293", ok), ("show", "ann 0\nbo 494"))),
        case("no fee to oneself", "A transfer to the same account has no fee.", talk(*start, ("transfer ann ann 500", ok), ("show", "ann 500\nbo 0"), ("transfer ann ann 501", "error: funds"))),
        case("the fee and the limit", "The fee goes to nobody.", talk(*start, ("limit bo 100", ok), ("transfer ann bo 101", "error: limit"), ("show", "ann 500\nbo 0"), ("transfer ann bo 100", ok), ("show", "ann 399\nbo 100"))),
        case("a part of a hold", part, talk(*start, ("hold ann 100 9", "hold 1"), ("capture 1 30", ok), ("table", "ann 470 400\nbo  0 0"), ("capture 1 71", "error: funds"), ("capture 1", ok), ("table", "ann 400 400\nbo  0 0"), ("capture 1", "error: hold"), ("hold ann 10 9", "hold 2"), ("capture 2 10", ok), ("release 2", "error: hold"), ("hold ann 10 9", "hold 3"), ("capture 3 4", ok), ("time 9", ok), ("capture 3 1", "error: hold"), ("table", "ann 386 386\nbo  0 0"), ("capture 9 1", "error: hold"), ("capture 3 0", "error: syntax"))),
        case("holds and credit", free, talk(*start, ("credit ann 100", ok), ("hold ann 600 5", "hold 1"), ("hold ann 1 5", "error: funds"), ("capture 1", ok), ("table", "ann -100 0\nbo  0 0"), ("limit ann 1", ok), ("deposit ann 101", ok), ("deposit ann 1", "error: limit"))),
        case("show and table", "`show` prints the accounts with a balance below 0 first and then the others, both in the order in which they were opened.", talk(("open a", ok), ("open b", ok), ("open c", ok), ("open d", ok), ("credit b 9", ok), ("credit d 9", ok), ("deposit a 1", ok), ("transfer d a 2", ok), ("transfer b a 7", ok), ("show", "b -8\nd -3\na 10\nc 0"), ("table", "a 10 10\nb -8 1\nc 0 0\nd -3 6"))),
        case("a failed batch", "The new forms can be used in a batch, too.", talk(*start, ("hold ann 100 9", "hold 1"), ("batch", None), ("capture 1 40", None), ("credit bo 70", None), ("transfer bo ann 50", None), ("credit ann x", None), ("end", "error: line 4: syntax"), ("table", "ann 500 400\nbo  0 0"), ("capture 1 100", ok), ("batch", None), ("credit bo 70", None), ("transfer bo ann 69", None), ("hold ann 9 9", None), ("capture 2 4", None), ("end", "ok 4"), ("table", "ann 465 460\nbo  -70 0"), ("capture 2", ok), ("table", "ann 460 460\nbo  -70 0"))),
        case("time and nothing", STAYS, talk(("time 0", ok), ("open a", ok), ("credit a 0", ok), ("time 1", ok), ("time 1", ok), ("time 0", "error: time"), ("time 2", ok), ("show", "a 0"))),
        before("credit", "open a\nopen a\npay\nopen b c\nlimit a 9\ndeposit a 10\ndeposit a 9\nlimit a 8\nopen b\ntransfer a b 10\ntransfer a c 1\nshow\nhold a 3 4\nhold a 7 4\ntime 3\nrelease 1\nrelease 1\ntime 2\nbatch\nopen c\ndeposit c x\nend\ntable\nclose a\nclose b\nbatch\nopen q\n"),
        *randoms("credit", "Some of this has to change:"),
        *steady("credit"),
    ]


def daybook():
    spaces = "Spaces around a field don't belong to it, and neither do spaces around the quotes of a field in quotes."
    place = "its line goes before the first line with a later date, and to the end only if there is none."
    add = "The quantity is added to the first such line, which stays where it is, and the answer is `ok, now N` with the new quantity."
    f = "orders/ann.txt"
    have = {f: "2024-01-05 1 milk\n"}
    def one(name, cites, had, lines, said, now):
        return case(name, cites, ("write", {f: had}), run("".join(l + "\n" for l in lines), said), ("files", {f: now}))
    return [
        one("spaces", spaces, "2024-01-05 1 milk\n", ["  ann , black  bread ,  2 , 2024-02-01 ", 'ann,  " tea "  ,3,2024-02-02', 'ann ,"x,y" z,1,2024-02-02', 'ann, x "y",1,2024-02-02', "ann,   ,1,2024-02-02", 'ann," ",1,2024-02-02'],
            "ok\nok\nerror: quote\nerror: quote\nerror: item\nok\n3 stored, 3 refused\n", "2024-01-05 1 milk\n2024-02-01 2 black  bread\n2024-02-02 3  tea \n2024-02-02 1  \n"),
        one("only the space", "Only the space character counts.", "2024-01-05 1 milk\n", ["ann,\ttea,1,2024-02-01", "ann,tea\u00a0,1,2024-02-01", "ann\t,tea,1,2024-02-01", "ann,tea,\t1,2024-02-01"], "ok\nok\nerror: customer\nerror: quantity\n2 stored, 2 refused\n", "2024-01-05 1 milk\n2024-02-01 1 \ttea\n2024-02-01 1 tea\u00a0\n"),
        one("sorted in", place, "2024-01-05 1 milk\n2024-03-01 1 tea\n", ["ann,rice,1,2024-02-01", "ann,salt,1,2024-01-05", "ann,oil,1,31.12.2023", "ann,jam,1,2024-03-01", "ann,egg,1,2024-03-02"], "ok\nok\nok\nok\nok\n5 stored, 0 refused\n",
            "2023-12-31 1 oil\n2024-01-05 1 milk\n2024-01-05 1 salt\n2024-02-01 1 rice\n2024-03-01 1 tea\n2024-03-01 1 jam\n2024-03-02 1 egg\n"),
        one("an old file isn't sorted", "The files that are there can have their lines in any order, and the same item more than once: that's how they were written up to now.", "2024-03-01 1 tea\n2024-01-05 2 milk\n2024-04-01 5 jam\n2024-01-05 3 milk\n", ["ann,rice,1,2024-02-01", "ann,milk,4,2024-01-05", "ann,nut,1,2024-03-01"], "ok\nok, now 6\nok\n3 stored, 0 refused\n",
            "2024-02-01 1 rice\n2024-03-01 1 tea\n2024-01-05 6 milk\n2024-03-01 1 nut\n2024-04-01 5 jam\n2024-01-05 3 milk\n"),
        one("added", add, "2024-01-05 1 milk\n2024-01-05 1 Milk\n", ["ann,milk,007,05.01.2024", 'ann,"milk ",1,2024-01-05', "ann,milk,1,2024-01-06", "ann,Milk,2,2024-01-05"], "ok, now 8\nok\nok\nok, now 3\n4 stored, 0 refused\n", "2024-01-05 8 milk\n2024-01-05 3 Milk\n2024-01-05 1 milk \n2024-01-06 1 milk\n"),
        one("more than 999", "If it would be more than 999, the answer is `error: quantity`, and nothing is stored.", "2024-01-05 990 milk\n2024-01-05 1 milk\n", ["ann,milk,10,2024-01-05", "ann,milk,9,2024-01-05", "ann,milk,1,2024-01-05"], "error: quantity\nok, now 999\nerror: quantity\n1 stored, 2 refused\n", "2024-01-05 999 milk\n2024-01-05 1 milk\n"),
        one("odd characters in items", "also what an item can have in it", "2024-01-05 1 a\rb\n2024-01-05 2 x\u2028y\n", ["ann,a\rb,1,2024-01-05", "ann,x\u2028y,1,2024-01-05", "ann,c\x0cd\x1c,1,2024-01-04"], "ok, now 2\nok, now 3\nok\n3 stored, 0 refused\n", "2024-01-04 1 c\x0cd\x1c\n2024-01-05 2 a\rb\n2024-01-05 3 x\u2028y\n"),
        case("a new customer", place, ("write", have), run("bob,tea,1,2024-02-02\nbob,tea,1,2024-02-01\nbob,tea,2,2024-02-02\n", "ok\nok\nok, now 3\n3 stored, 0 refused\n"), ("files", {**have, "orders/bob.txt": "2024-02-01 1 tea\n2024-02-02 3 tea\n"})),
        before("daybook", 'ann,"a ""b""",2,2024-02-29\nann,a"b,2,2024-02-29\nAnn,x,0,1\nann,x,1000,2024-03-01\nann,x,1,2023-02-29\nann,x,1\nann,,x,1\nann,' + "x" * 31 + ",1,2024-03-01\nann,x,1,2024-3-1\n\n", have),
        *randoms("daybook", "The way in which orders are read and stored has to change:"),
        *steady("daybook"),
    ]


def bills():
    rebate = "So the deliveries of an item add up to its price, and the price of an order is the sum of its items."
    limit = "`send` is refused with `error: limit` if the customer has a limit and would then owe more than it."
    start = [("item nut 0.05", ok), ("item pin 0.15", ok)]
    return [
        case("rounded for each item", rebate, talk(*start, ("rebate ann 10", ok), ("order ann nut 1 pin 1", "order 1: 0.17"), ("send 1 nut 1", "1 sent for 0.04"), ("send 1 pin 1", "1 sent for 0.13"), ("show 1", "ann, rebate 10%: 0.17 of 0.17\n1 nut at 0.05, 1 sent, 0 back\n1 pin at 0.15, 1 sent, 0 back"), ("account ann", "got 0.17, will get 0.00, paid 0.00, owes 0.17"), ("back 1 nut 1", "1 back for 0.04"), ("sales pin", "1 for 0.15"))),
        case("once for all pieces of an item", "once for all pieces of each item of the order", talk(*start, ("rebate ann 10", ok), ("order ann nut 3", "order 1: 0.13"), ("send 1 1", "1 sent for 0.04"), ("send 1 1", "1 sent for 0.05"), ("send 1 1", "1 sent for 0.04"), ("order ann nut 1 pin 2 nut 2", "order 2: 0.40"))),
        case("send and the limit", limit, talk(("item nut 1.00", ok), ("order ann nut 10", "order 1: 10.00"), ("limit ann 5.00", ok), ("send 1 6", "error: limit"), ("show 1", "ann, rebate 0%: 0.00 of 10.00\n10 nut at 1.00, 0 sent, 0 back"), ("send 1 5", "5 sent for 5.00"), ("send 1 1", "error: limit"), ("pay ann 1.00", "owes 4.00"), ("send 1 1", "1 sent for 1.00"), ("back 1 1", "1 back for 1.00"), ("send 1 1", "1 sent for 1.00"), ("order ann nut 1", "error: limit"))),
        case("other reasons first", "Every other reason to refuse comes first.", talk(("item nut 1.00", ok), ("order ann nut 10 pin 1", "error: item"), ("order ann nut 10", "order 1: 10.00"), ("limit ann 5.00", ok), ("send 1 11", "error: quantity"), ("send 1 pin 6", "error: item"), ("send 2 6", "error: order"), ("send 1 0", "error: syntax"), ("send 1 nut 6", "error: limit"))),
        case("open", "`open` leaves out the orders of customers who owe more than their limit.", talk(("item nut 1.00", ok), ("order ann nut 10", "order 1: 10.00"), ("order bo nut 2", "order 2: 2.00"), ("send 1 6", "6 sent for 6.00"), ("open", "1 ann: 4 nut\n2 bo: 2 nut"), ("limit ann 5.99", ok), ("open", "2 bo: 2 nut"), ("limit ann 6.00", ok), ("open", "1 ann: 4 nut\n2 bo: 2 nut"), ("limit ann 1.00", ok), ("pay ann 5.00", "owes 1.00"), ("open", "1 ann: 4 nut\n2 bo: 2 nut"))),
        case("merged customers and the limit", limit, talk(("item nut 1.00", ok), ("order ann nut 5", "order 1: 5.00"), ("order bo nut 5", "order 2: 5.00"), ("send 1 3", "3 sent for 3.00"), ("limit ann 4.00", ok), ("merge ann bo", ok), ("send 2 2", "error: limit"), ("send 2 1", "1 sent for 1.00"), ("pay bo 1.50", "owes 2.50"), ("open", "1 ann: 2 nut\n2 ann: 4 nut"))),
        case("drop an item", "`drop N ITEM` drops only this item, and answers as `drop N` does.", talk(*start, ("order ann nut 4 pin 3", "order 1: 0.65"), ("send 1 nut 1", "1 sent for 0.05"), ("drop 1 nut", "3 dropped"), ("show 1", "ann, rebate 0%: 0.05 of 0.50\n1 nut at 0.05, 1 sent, 0 back\n3 pin at 0.15, 0 sent, 0 back"), ("drop 1 nut", "error: sent"), ("drop 1 bolt", "error: item"), ("drop 2 nut", "error: order"), ("drop 1", "3 dropped"), ("drop 1", "error: sent"), ("drop 1 pin", "error: sent"), ("drop 1 pin 2", "error: syntax"))),
        case("pay", "`pay` answers with what the customer owes now, for example `owes 12.50`.", talk(("item nut 1.00", ok), ("pay ann 0.50", "owes -0.50"), ("order ann nut 2", "order 1: 2.00"), ("pay ann 0.50", "owes -1.00"), ("send 1 2", "2 sent for 2.00"), ("pay ann 0.25", "owes 0.75"), ("pay ann x", "error: syntax"), ("customers", "ann 0.75"))),
        case("offers and amounts", STAYS, talk(("item nut 5.00", ok), ("offer nut 3 4.00", ok), ("offer nut 6 3.00", ok), ("order ann nut 2", "order 1: 10.00"), ("order ann nut 3", "order 2: 12.00"), ("order ann nut 6", "order 3: 18.00"), ("order ann nut 9", "order 4: 27.00"), ("item pin 123456.00", ok), ("item pin 1234567.00", "error: syntax"), ("item pin 1.0", "error: syntax"), ("item pin 1.x0", "error: syntax"), ("item pin x.00", "error: syntax"), ("item pin .50", "error: syntax"), ("offer nut 1 1.00", "error: syntax"), ("rebate ann 100", ok), ("rebate ann 0", ok), ("order ann nut 1", "order 5: 5.00"))),
        before("bills", "item nut 2.50\nitem pin 0.10\noffer nut 10 2.00\nrebate ann 5\norder ann nut 12\nshow 1\nsend 1 5\nsend 1 8\nback 1 3\nshow 1\naccount ann\nlimit bo 5.00\norder bo pin 51\norder bo pin 50\nsend 2 50\norder bo pin 1\ncustomers\ndrop 2\ndrop 1\nopen\nsales nut\nsales nail\nmerge ann ann\nrebate ann 101\nshow 9\ndrop 9\nopen 1\n"),
        *randoms("bills", "Some of this has to change:"),
        *steady("bills"),
    ]


def rooms():
    clean = "Between two bookings of a room there now have to be at least 15 minutes, to clean it."
    late = "Half hours that begin at 18:00 or later cost half as much again, and so do all half hours on a Saturday or Sunday; there is no more than one such addition."
    a = [("room a 4 1000", ok)]
    return [
        case("cleaning", clean, talk(*a, ("book ann a 1 10:00 11:00", "booking 1: a, 20.00"), ("book bo a 1 11:00 12:00", "error: taken"), ("book bo a 1 11:14 12:00", "error: taken"), ("book bo a 1 11:15 12:00", "booking 2: a, 20.00"), ("book cy a 1 09:00 09:46", "error: taken"), ("book cy a 1 09:00 09:45", "booking 3: a, 20.00"), ("book cy a 2 11:00 12:00", "booking 4: a, 20.00"))),
        case("the same person", "If both are by the same person, they can still follow each other directly.", talk(*a, ("book ann a 1 10:00 11:00", "booking 1: a, 20.00"), ("book ann a 1 11:00 12:00", "booking 2: a, 20.00"), ("book ann a 1 11:59 12:30", "error: taken"), ("move 1 1 09:00 10:59", "booking 1: a, 40.00"), ("book bo a 1 12:15 13:00", "booking 3: a, 20.00"), ("move 2 1 11:00 12:01", "error: taken"), ("book ann a 1 13:00 14:00", "error: taken"))),
        case("free is for everybody", "`free` isn't asked by anybody in particular, so it shows only rooms that are free for everybody.", talk(*a, ("room b 2 500", ok), ("book ann a 1 10:00 11:00", "booking 1: a, 20.00"), ("free 1 11:00 12:00 1", "b 2"), ("free 1 11:15 12:00 1", "a 4\nb 2"), ("free 1 09:00 09:50 3", "none"), ("free 2 10:00 11:00 3", "a 4"))),
        case("midnight", "Midnight ends a day: what is on another day is never in the way.", talk(*a, ("book ann a 1 23:00 24:00", "booking 1: a, 30.00"), ("book bo a 2 00:00 00:30", "booking 2: a, 10.00"), ("free 2 00:40 01:00 1", "none"), ("free 2 00:45 01:00 1", "a 4"))),
        case("evenings and weekends", late, talk(("room a 4 999", ok), ("book ann a 1 17:15 18:16", "booking 1: a, 34.97"), ("book ann a 1 18:30 19:30", "booking 2: a, 29.97"), ("book ann a 6 09:00 09:30", "booking 3: a, 14.99"), ("book ann a 7 19:00 20:00", "booking 4: a, 29.97"), ("book ann a 8 17:59 18:29", "booking 5: a, 9.99"), ("book ann a 13 08:00 08:01", "booking 6: a, 14.99"), ("book ann a 5 08:00 08:31", "booking 7: a, 19.98"), ("bill ann", "7 bookings, 154.86"))),
        case("find takes the smallest", "`find` takes the room with the fewest seats that is free and big enough.", talk(("room big 9 100", ok), ("room a 4 900", ok), ("room b 4 800", ok), ("room c 4 800", ok), ("find ann 2 1 10:00 10:30", "booking 1: b, 8.00"), ("find ann 2 1 10:00 10:30", "booking 2: c, 8.00"), ("find ann 2 1 10:00 10:30", "booking 3: a, 9.00"), ("find ann 2 1 10:00 10:30", "booking 4: big, 1.00"), ("find ann 2 1 10:00 10:30", "error: none"), ("find bo 2 1 10:30 11:00", "error: none"), ("find ann 5 1 10:30 11:00", "booking 5: big, 1.00"), ("find ann 1 1 10:30 11:00", "booking 6: b, 8.00"))),
        case("move doesn't make it cheaper", "A booking doesn't become cheaper by `move`: if the new time would cost less, the price stays as it was.", talk(*a, ("book ann a 6 10:00 11:00", "booking 1: a, 30.00"), ("move 1 1 10:00 11:00", "booking 1: a, 30.00"), ("show 1", "ann in a, day 1 10:00-11:00, 30.00"), ("move 1 1 10:00 12:00", "booking 1: a, 40.00"), ("move 1 1 10:30 11:00", "booking 1: a, 40.00"), ("usage", "a: 30 minutes, 40.00"), ("move 1 1 10:15 10:45", "booking 1: a, 40.00"))),
        before("rooms", "room a 4 1000\nroom a 4 1\nroom b 0 1\nroom c 2 300\nbook ann a 1 10:00 11:01\nbook bo a 1 10:30 10:40\nbook bo z 1 10:00 11:00\nbook bo a 1 11:00 11:00\nbook bo a 1 11:00 25:00\nbook bo a 1 9:00 10:00\nfind bo 3 1 13:00 14:00\nfind bo 9 1 13:00 14:00\nday 1\nday 2\nshow 2\nshow 3\ncancel 2\ncancel 2\nmove 1 2 10:00 12:00\nbill ann\nbill bo\nusage\nfree 2 08:00 09:00 1\nfly\n"),
        *randoms("rooms", "The rules for prices and for free rooms change:"),
        *steady("rooms"),
    ]


def league():
    direct = "For all teams with this number of points, take only the matches between them: more points in these matches are better, and then the higher difference of goals in these matches."
    once = "The comparison is made once for all teams with the same points, and isn't started again for a part of them."
    t = lambda *names: [(f"team {n}", ok) for n in names]
    r = lambda *rs: [(f"result {x}", ok) for x in rs]
    return [
        case("matches against each other", direct, talk(*t("a", "b", "c"), *r("a b 1:0", "c a 1:0", "b c 9:0", "b a 0:0", "a c 0:0"), ("table", "1. a 4 1-2-1 1:1 5\n2. b 3 1-1-1 9:1 4\n3. c 3 1-1-1 1:9 4"), ("result c b 0:0", ok), ("table", "1. b 4 1-2-1 9:1 5\n2. a 4 1-2-1 1:1 5\n3. c 4 1-2-1 1:9 5"))),
        case("two teams", direct, talk(*t("a", "b", "c"), *r("a b 0:1", "a c 5:0", "b c 0:1", "c a 1:2", "c b 0:0"), ("leader", "a by 2"), ("result b a 0:2", ok), ("team-info b", "b: place 3 of 3, 4 points\nhome 0-0-2 0:3\naway 1-1-0 1:0"), ("team-info c", "c: place 2 of 3, 4 points\nhome 0-1-1 1:2\naway 1-0-1 1:5"))),
        case("not started again", once, talk(*t("a", "b", "c", "d"), *r("a b 1:0", "b c 1:0", "c a 1:0", "b a 0:0", "a d 0:0", "c b 0:0", "a c 3:3", "d c 0:0", "d b 0:0"), ("leader", "a c b"))),
        case("equal in everything", "If teams are still equal, it goes on as today, with the difference of goals and the goals of all matches.", talk(*t("b", "a", "c", "d"), *r("a b 1:1", "a c 2:0", "b d 3:1"), ("table", "1. b 2 1-1-0 4:2 4\n2. a 2 1-1-0 3:1 4\n3. d 1 0-0-1 1:3 0\n4. c 1 0-0-1 0:2 0"), ("result a c 3:1", "corrected"), ("table", "1. a 2 1-1-0 4:2 4\n1. b 2 1-1-0 4:2 4\n3. c 1 0-0-1 1:3 0\n3. d 1 0-0-1 1:3 0"))),
        case("corrected", "A `result` for a match that has been played already corrects it, and the answer is `corrected`.", talk(*t("a", "b"), ("result a b 1:0", ok), ("result b a 1:1", ok), ("form a", "WD"), ("result a b 0:2", "corrected"), ("form a", "LD"), ("form b", "WD"), ("match a b", "a 0:2 b"), ("open", "none"), ("remove a b", ok), ("result a b 1:0", ok), ("form a", "DW"), ("result a a 1:0", "error: same"), ("result a c 1:0", "error: team"))),
        case("minus", "Several of them add up, and a team can have less than 0 points.", talk(*t("a", "b", "c"), *r("a b 1:0", "b a 2:0"), ("minus a 1", ok), ("table", "1. b 2 1-0-1 2:1 3\n2. a 2 1-0-1 1:2 2\n3. c 0 0-0-0 0:0 0"), ("minus a 3", ok), ("table", "1. b 2 1-0-1 2:1 3\n2. c 0 0-0-0 0:0 0\n3. a 2 1-0-1 1:2 -1"), ("leader", "b by 3"), ("minus a 0", "error: syntax"), ("minus d 1", "error: team"), ("minus a 100", "error: syntax"), ("minus a", "error: syntax"), ("team-info a", "a: place 3 of 3, -1 points\nhome 1-0-0 1:0\naway 0-0-1 0:2"))),
        case("minus isn't part of the comparison", "but not in the comparison of matches against each other, which has nothing to do with them", talk(*t("a", "b", "c", "d"), *r("a b 1:0", "a c 2:0", "b d 1:0"), ("minus a 3", ok), ("table", "1. a 2 2-0-0 3:0 3\n2. b 2 1-0-1 1:1 3\n3. d 1 0-0-1 0:1 0\n4. c 1 0-0-1 0:2 0"))),
        case("leader", "`leader` is about points alone: it names all teams that have the most points, in the order of the table.", talk(("leader", "none"), *t("a"), ("leader", "a"), *t("b", "c"), ("leader", "a b c"), *r("c b 1:0", "a b 3:0"), ("leader", "a c"), ("minus a 1", ok), ("leader", "c by 1"))),
        case("best", STAYS, talk(*t("a", "b", "c", "d"), *r("a b 1:0", "c b 2:0"), ("best 4", "c 2\na 1"), ("best 1", "c 2"), ("best 12", "c 2\na 1"), ("best 100", "error: syntax"))),
        before("league", "team a\nteam a\nteam b\nteam c\nresult a b 2:1\nresult b\nresult b a 1\nresult b c 1:1\nresult c a 100:1\nresult c a 0:4\nmatch a b\nmatch b a\nform a\nform c\nform d\ntable\nteam-info c\nbest 2\nbest 0\nopen\nremove c a\nremove c a\nform a\nopen\nleader\nfly\n"),
        *randoms("league", "The rules of the league change:"),
        *steady("league"),
    ]


def sheet():
    power = "`^` binds more strongly than a minus sign before it, so `-2^2` is -4, and it's worked out from the right: `2^3^2` is `2^(3^2)`."
    area = "In an area such as `A1:B3`, functions leave out cells that are empty or hold a text, also if the text is the result of a formula."
    alone = "Everywhere else an empty cell still counts as 0, and a text is still `#value`, also as an argument of its own such as `A1` in `sum(A1,B1:B3)`."
    dollar = "In a formula, a `$` before the letter or the number of a cell keeps it as it is when the formula is copied: `$A1`, `A$1` or `$A$1`."
    half = "a half is now rounded away from zero: 0.125 is shown as `0.13`, and -0.125 as `-0.13`"
    def f(*pairs):
        return talk(*(p for i, (x, want) in enumerate(pairs) for p in ((f"set Z{i + 1} ={x}", ok), (f"get Z{i + 1}", want))))
    return [
        case("powers", power, f(("-2^2", "-4"), ("2^3^2", "512"), ("(-2)^2", "4"), ("2^-1", "0.5"), ("2^-2^2", "0.06"), ("-2^-2", "-0.25"), ("3-2^2", "-1"), ("2*-3^2", "-18"), ("--2^2", "4"), ("2^3*2", "16"), ("12/2^2", "3"), ("(2^3)^2", "64"), ("0^-1", "#div"), ("2^0.5", "#value"))),
        case("areas", area, talk(("set A1 5", ok), ("set A2 text", ok), ("set A3 =A2", ok), ("set A4 -1", ok), ("set A5 =1/0", ok), ("set B1 =sum(A1:A4)", ok), ("get B1", "4"), ("set B2 =avg(A1:A4)", ok), ("get B2", "2"), ("set B3 =min(A1:A3)", ok), ("get B3", "5"), ("set B4 =max(C1:C9,A4)", ok), ("get B4", "-1"), ("set B5 =count(A4:A1)", ok), ("get B5", "2"), ("set B6 =count(A1:A5)", ok), ("get B6", "#div"))),
        case("nothing left", "If nothing is left, `sum`, `count`, `min` and `max` give 0, and `avg` gives `#div`.", talk(("set A1 text", ok), ("set B1 =sum(A1:A9)", ok), ("set B2 =count(A1:A9)", ok), ("set B3 =min(A1:A9)", ok), ("set B4 =max(A2:A9)", ok), ("set B5 =avg(A1:A9)", ok), ("set B6 =avg(A2:A9,3)", ok), ("show", "A1 text\nB1 0\nB2 0\nB3 0\nB4 0\nB5 #div\nB6 3"))),
        case("not in an area", alone, talk(("set A1 text", ok), ("set A2 4", ok), ("set B1 =sum(A1,A2:A3)", ok), ("get B1", "#value"), ("set B2 =avg(A2,A9)", ok), ("get B2", "2"), ("set B3 =min(A9,A2)", ok), ("get B3", "0"), ("set B4 =A9+1", ok), ("get B4", "1"), ("set B5 =A1+1", ok), ("get B5", "#value"), ("set B6 =count(A9)", ok), ("get B6", "1"), ("get A9", "0"))),
        case("dollars", dollar, talk(("set A1 =$B1+B$1+$B$1+B1", ok), ("copy A1 C3", ok), ("text C3", "=$B3+D$1+$B$1+D3"), ("copy C3 A1", ok), ("text A1", "=$B1+B$1+$B$1+B1"), ("set B1 2", ok), ("get A1", "8"), ("users B1", "A1 C3"), ("copy A1 Z1", "error: copy"), ("set A5 =$Z$99", ok), ("copy A5 Z99", ok), ("text Z99", "=$Z$99"), ("get Z99", "#loop"))),
        case("dollars in areas", "This holds in areas, too.", talk(("set A1 1", ok), ("set A2 2", ok), ("set A3 3", ok), ("set B1 =sum(A$1:A1)", ok), ("copy B1 B2", ok), ("copy B1 B3", ok), ("text B3", "=sum(A$1:A3)"), ("get B3", "6"), ("get B2", "3"), ("users A2", "B2 B3"), ("set C1 =$", "error: formula"), ("set C1 =$$A1", "error: formula"), ("set C1 =sum($A$1:$A$3)", ok), ("get C1", "6"))),
        case("rounding", half, f(("1/8", "0.13"), ("-1/8", "-0.13"), ("5/1000", "0.01"), ("-5/1000", "-0.01"), ("1/3", "0.33"), ("-2/3", "-0.67"), ("4/1000", "0"), ("-4/1000", "0"), ("2.675", "2.68"), ("0.375", "0.38"), ("1.995", "2"), ("100", "100"), ("99.995", "100"))),
        case("limits of powers", power, f(("0^0", "1"), ("5^0", "1"), ("0^1", "0"), ("2^21", "#value"), ("2^20", "1048576"), ("1000^2", "1000000"), ("1001^2", "#value"), ("(0-1001)^1", "#value"), ("2^-20", "0"), ("2^-21", "#value"), ("1001^0", "#value"))),
        before("sheet", "set A1 5\nset A2 =A1*2+1\nget A2\nset A3 =(A1+A2)/A4\nget A3\nset B1 =B1\nget B1\nset B2 text with words\nset B3 =B2\nget B3\nget B4\nset B4 =B2*2\nget B4\nset C1 =sum(A1,2,3)-max(A1,7)\nget C1\ncopy A2 B9\ntext B9\ncopy A2 A1\ntext B2\nclear B1\ncopy B1 A1\nshow\nusers A1\nset C1 =sum()\nset c1 5\nget A100\nset D1 =1/4\nget D1\nset D1 =2 ^ 3\nget D1\nfly\n"),
        *randoms("sheet", "Some of the results have to change:"),
        *steady("sheet"),
    ]


def query():
    down = "With `down`, too, rows with the same value stay in the order that they had."
    data = {"data/a.csv": "id,name,n\n1,x,5\n2,,\n3,x,5\n,y,7\n4,z,\n5,7,-2\n", "data/b.csv": "name,k\nx,1\nx,2\n,3\n07,4\n", "data/none.csv": "a,b\n,1\n,\n"}
    def q(name, cites, *pairs):
        return case(name, cites, ("write", data), talk(("t = load a", "6 rows"), ("u = load b", "4 rows"), ("e = load none", "2 rows"), *pairs))
    return [
        q("where", "`where` never takes a row with an empty value in the column that it looks at, whatever the operator is.", ("a = where t name != x", "3 rows"), ("print a", "id | name | n\n | y | 7\n4 | z | \n5 | 7 | -2"), ("b = where t n < 9", "4 rows"), ("c = where t n != 5", "2 rows"), ("d = where t n > 5", "1 rows"), ("d = where t n ~ 5", "error: operator"), ("d = where t zz = 5", "error: column"), ("f = where e a != 1", "0 rows")),
        q("order", "`order` puts rows with an empty value in this column last, also with `down`, and they stay in the order that they had.", ("a = order t n", "6 rows"), ("print a", "id | name | n\n5 | 7 | -2\n1 | x | 5\n3 | x | 5\n | y | 7\n2 |  | \n4 | z | "), ("b = order t n down", "6 rows"), ("print b", "id | name | n\n | y | 7\n1 | x | 5\n3 | x | 5\n5 | 7 | -2\n2 |  | \n4 | z | ")),
        q("the same value", down, ("a = order t name down", "6 rows"), ("b = pick a id name", "6 rows"), ("print b", "id | name\n4 | z\n | y\n1 | x\n3 | x\n5 | 7\n2 | ")),
        q("top", "`top` shows the first row of this order, or `nothing` if every row has an empty value there.", ("top t n", " | y | 7"), ("top t name", "4 | z | "), ("top e a", "nothing"), ("top e b", " | 1"), ("w = where t n = 5", "2 rows"), ("top w n", "1 | x | 5"), ("w = where t n = 99", "0 rows"), ("top w n", "nothing")),
        q("sum and group", "`sum` and the sum of `group` leave empty values out; if there's nothing else, the sum is 0.", ("sum t n", "15"), ("sum e a", "0"), ("sum t name", "error: number"), ("a = group t name n", "5 rows"), ("print a", "name | rows | sum\n7 | 1 | -2\nx | 2 | 10\ny | 1 | 7\nz | 1 | 0\n | 1 | 0"), ("b = group e a b", "1 rows"), ("print b", "a | rows | sum\n | 2 | 1"), ("c = group t n name", "error: number")),
        q("join", "They stand in their usual place, once, with empty values in the columns of the second table.", ("a = join t u name", "8 rows"), ("print a", "id | name | n | k\n1 | x | 5 | 1\n1 | x | 5 | 2\n2 |  |  | \n3 | x | 5 | 1\n3 | x | 5 | 2\n | y | 7 | \n4 | z |  | \n5 | 7 | -2 | 4"), ("sum a k", "10")),
        q("join, row for row", "An empty value in the common column isn't the same as any other, not even as another empty one.", ("a = join u t name", "6 rows"), ("print a", "name | k | id | n\nx | 1 | 1 | 5\nx | 1 | 3 | 5\nx | 2 | 1 | 5\nx | 2 | 3 | 5\n | 3 |  | \n07 | 4 | 5 | -2"), ("b = join t t name", "error: twice"), ("c = pick t name", "6 rows"), ("d = unique c", "5 rows"), ("f = join c u name", "8 rows")),
        case("save", "`print` and `save` write an empty value as nothing", ("write", data), talk(("t = load a", "6 rows"), ("a = order t n down", "6 rows"), ("b = pick a n id", "6 rows"), ("save b out", ok)), ("files", {**data, "data/out.csv": "n,id\n7,\n5,1\n5,3\n-2,5\n,2\n,4\n"})),
        q("the words of a line", STAYS, ("a = where t n", "error: syntax"), ("a = order t n up", "error: syntax"), ("a = order t", "error: syntax"), ("a = pick t id n name", "6 rows"), ("a = unique t t", "error: syntax"), ("a = pick t id", "6 rows"), ("a = group t name", "error: syntax"), ("a = where t n >= 5", "3 rows"), ("a = where t n <= 5", "3 rows"), ("a = where t n < 5", "1 rows"), ("a = where t n > -2", "3 rows"), ("a = where t name < x", "1 rows"), ("a = where t name > 7", "4 rows"), ("a = load a b", "error: syntax"), ("a = pick t", "error: syntax"), ("a = join t u", "error: syntax")),
        before("query", "t = load b\nprint t\na = where t k > 1\nprint a\na = where a n = 1\nb = order t k down\nprint b\nc = order t name\nprint c\nd = group t name k\nprint d\nd = unique t\nd = pick t k name\nprint d\ntop t k\nsum t k\nsum t name\nz = load zz\nz = load bad\nz = load ../b\nz = pick t k k\nprint z\nsave d out\nfly\n", {"data/b.csv": "name,k\nx,1\ny,02\n5,3\nY,-4\n", "data/bad.csv": "a,b\n1\n"}),
        *randoms("query", "An empty value in a table means that something isn't known."),
        *steady("query"),
    ]


def wrap():
    under = "The second and all further lines of an item begin under the first word of the item, not under its mark."
    count = "The first item of a list has the number that was typed, and each further one has one more than the one before, whatever was typed."
    ends = "What ends a list is a block that isn't an item, an item that is less deep, or an item with `-` on the same level."
    wide = "The numbers of a list are as wide as the widest of them: shorter ones get spaces before them, so that all its items begin in the same column."
    cut = "There it's cut, so that it fills each line to the end."
    gap = "Several such lines count as one, and at the beginning or the end of a quote there's none."
    p = lambda x, y: run(".width 20\n" + x, y)
    return [
        case("further lines", under, p("- one two three four five\nsix\n  - one two three four five\n12. one two three four\n", "- one two three four\n  five six\n  - one two three\n    four five\n12. one two three\n    four\n")),
        case("numbers are counted", count, p("3. a\n3. b\n\n1. c\n  7. x\n  7. y\n9. d\n", "3. a\n4. b\n5. c\n  7. x\n  8. y\n6. d\n")),
        case("what ends a list", ends, p("1. a\n- b\n1. c\n  1. d\n  - e\n  1. f\n1. g\n  5. h\n\ntext\n\n1. i\n1. j\n# T\n1. k\n", "1. a\n- b\n1. c\n  1. d\n  - e\n  1. f\n2. g\n  5. h\n\ntext\n\n1. i\n2. j\n\nT\n=\n\n1. k\n")),
        case("deeper lists are their own", "Deeper items don't end it, and have lists of their own.", p("1. a\n  1. b\n    1. c\n  1. d\n1. e\n  1. f\n  - g\n1. h\n", "1. a\n  1. b\n    1. c\n  2. d\n2. e\n  1. f\n  - g\n3. h\n")),
        case("as wide as the widest", wide, p("8. a a a a a a a a a a\n  9. x\n8. b\n8. c a a a a a a a a a\n", " 8. a a a a a a a a\n    a a\n  9. x\n 9. b\n10. c a a a a a a a\n    a a\n")),
        case("widths of two lists", wide, p("99. a\n99. b\n- c\n1. d\n1. e\n", " 99. a\n100. b\n- c\n1. d\n2. e\n")),
        case("long words", cut, p("ab " + "0123456789" * 5 + " cd\n\n- " + "0123456789" * 3 + " e\n\n" + "x" * 20 + " y\n", "ab\n01234567890123456789\n01234567890123456789\n0123456789 cd\n\n- 012345678901234567\n  890123456789 e\n\n" + "x" * 20 + "\ny\n")),
        case("long words in titles and quotes", cut, p("# a " + "b" * 25 + "\n> " + "c" * 40 + " d\n", "A\n" + "B" * 20 + "\n" + "B" * 5 + "\n" + "=" * 20 + "\n\n> " + "c" * 18 + "\n> " + "c" * 18 + "\n> cccc d\n")),
        case("quotes", gap, p(">\n> one two three four five\n>\n>\n> six\n>\n\n> a\n> b\n", "> one two three four\n> five\n>\n> six\n\n> a b\n")),
        case("questions", "also the answers to `.contents`, `.count` and `.links`", run("# One\n1. a b\n1. c\n>\n> d\n>\n# Two\n" + "x" * 90 + "\n.contents\n", "One: 4 words\nTwo: 1 words\n"), run("# One\n1. a b\n1. c\n>\n> d\n>\n.count\n", "1 title, 2 item, 1 quote\n")),
        case("links and contents", "also the answers to `.contents`, `.count` and `.links`", run("```\nhttps://no.example\n```\nsee (https://a.example), https://b.example.\n- https://a.example\n.links\n", "https://a.example\nhttps://b.example\n"), run("no links here\n.links\n", "no links\n"), run("before\n```\nx y\n```\n# T\n```\na b c\n```\none two\n.contents\n", "T: 2 words\n"), run("text\n.contents\n", "no titles\n")),
        before("wrap", "# A title of  some words\nfirst line\nsecond line  with  gaps\n\n\nnext\n.width 24\nnow it is not as wide as it was before\n- one\n- two\n      - deep\n1. x\n> a quote that is longer than the line is\n> and on\n```\n  as   it is\n\n1. x\n```\nend\n.width 5\n#x\n"),
        *randoms("wrap", "The page has to look different in some places:"),
        *steady("wrap"),
    ]


NEW = (returns, credit, daybook, bills, rooms, league, sheet, query, wrap)
TASKS = {**{t: v2.TASKS[t] for t in OLD}, **{f.__name__: f for f in NEW}}
