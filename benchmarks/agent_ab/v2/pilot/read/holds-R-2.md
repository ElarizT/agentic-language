# holds-R-2

16 turns, 125 seconds, $0.025. Long steps are shortened; all of it is in `holds-R-2/transcript.jsonl`.

**Runs:**

````sh
ls -la && ls tests && ratchet spec 2>&1 | head -300
````

Gets:

````text
total 28
drwxr-xr-x 3 root root 4096 Dec 24 22:11 .
drwxr-xr-x 3 root root 4096 Dec 24 22:11 ..
-rw-r--r-- 1 root root 1135 Dec 24 22:11 command.rat
-rw-r--r-- 1 root root 1829 Dec 24 22:11 ledger.rat
-rw-r--r-- 1 root root 1248 Dec 24 22:11 main.rat
-rw-r--r-- 1 root root  170 Dec 24 22:11 report.rat
drwxr-xr-x 6 root root 4096 Dec 24 22:11 tests
accounts
batches
limits
mistakes
run.sh
# Ratchet: the whole language

```ratchet
use "std/json.rat"                        // flat namespace; relative paths work too

const LIMIT: int = 100
struct Item { name: str, qty: int, tags: [str] }
enum Shape { Circle(float), Rect(float, float), Empty }

fn area(s: Shape) -> float
  ex area(Rect(2.0, 3.0)) 
... 2,334 more characters
````

**Runs:**

````sh
for f in command.rat ledger.rat main.rat report.rat; do echo "=== $f"; cat -n $f; done; echo; cat tests/run.sh; ls -R tests | head -50
````

Gets:

````text
=== command.rat
     1	// Takes the lines of the input apart. A command that can't be carried out fails with the reason.
     2	struct Command { verb: str, args: [str] }
     3	
     4	// How many words follow each verb.
     5	fn words(verb: str) -> int? {
     6	  match verb {
     7	    "open" | "close" => return some(1)
     8	    "deposit" | "limit" => return some(2)
     9	    "transfer" => return some(3)
    10	    _ => return none
    11	  }
    12	}
    13	
    14	fn parse(line: str) -> Command fails
    15	  ex parse("open a") == Command { verb: "open", args: ["a"] }
    16	  ex parse("open") fails
    17	{
    18	  var args = split(line, " ")
    19	  let verb = remove_at(mut args
... 2,334 more characters
````

**Runs:**

````sh
for t in tests/*/; do echo "=== $t"; echo "--- in"; cat $t/in; echo "--- out"; cat $t/out; done; bash tests/run.sh; which ratchet
````

Gets:

````text
=== tests/accounts/
--- in
open ann
open bob
open ann
deposit ann 50
deposit bob 7
deposit cy 1
transfer ann bob 20
transfer ann bob 31
transfer bob ann 27
show
close ann
close bob
show
--- out
ok
ok
error: exists
ok
ok
error: account
ok
error: funds
ok
ann 57
bob 0
error: funds
ok
ann 57
=== tests/batches/
--- in
open a
batch
deposit a 5
open b
transfer a b 2
end
show
batch
open c
deposit c 1
transfer c a 2
deposit a 9
end
show
batch
end
batch
show
end
batch
open d
--- out
ok
ok 3
a 3
b 2
error: line 3: funds
a 3
b 2
ok 0
error: line 1: unknown
error: no end
=== tests/limits/
--- in
open a
open b
limit a 100
deposit a 101
deposit a 100
deposit b 5
transfer b a 5
limit a 99
limit a 105
trans
... 474 more characters
````

**Runs:**

````sh
cp -r . /tmp/orig && for f in command ledger main report; do echo "== $f"; ratchet ls $f.rat; done; ratchet ctx ledger.rat take 2>&1 | head -40
````

Gets:

````text
== command
1e72610396 struct Command { verb: str, args: [str] }
c32debae4a fn words(verb: str) -> int?
39e62cbb4b fn parse(line: str) -> Command fails
3a060e6053 fn amount(text: str) -> int fails
== ledger
54e5f1cf72 struct Ledger { balances: {str: int}, limits: {str: int} }
b9c2c8d2dd fn balance(l: Ledger, name: str) -> int fails
be72e6c218 fn put(mut l: Ledger, name: str, n: int) fails
3e40982c6c fn take(mut l: Ledger, name: str, n: int) fails
8f6630f078 fn transfer(mut l: Ledger, source: str, target: str, n: int) fails
6e8a2ffd3e fn apply(mut l: Ledger, c: Command) -> str fails
1e72610396 struct Command { verb: str, args: [str] }
c32debae4a fn words(verb: str) -> int?
39e62cbb4b fn parse(
... 1,846 more characters
````

**Runs:**

````sh
cat > /tmp/ledger_struct.txt <<'EOF'
// A reservation: NAME's money of AMOUNT, held while the clock is below UNTIL.
struct Hold { name: str, amount: int, until: int }

// Both maps in the order in which the accounts were opened. No limit: not in `limits`.
// The clock, the live and past holds by ID, and the ID of the next hold.
struct Ledger { balances: {str: int}, limits: {str: int}, clock: int, holds: {int: Hold}, next: int }
EOF
sed -i -e '4,5d' ledger.rat && sed -i -e '3r /tmp/ledger_struct.txt' ledger.rat && head -12 ledger.rat && ratchet check ledger.rat 2>&1 | head -30
````

Gets:

````text
// The accounts, and what the commands do to them.
use "command.rat"

// A reservation: NAME's money of AMOUNT, held while the clock is below UNTIL.
struct Hold { name: str, amount: int, until: int }

// Both maps in the order in which the accounts were opened. No limit: not in `limits`.
// The clock, the live and past holds by ID, and the ID of the next hold.
struct Ledger { balances: {str: int}, limits: {str: int}, clock: int, holds: {int: Hold}, next: int }

fn balance(l: Ledger, name: str) -> int fails {
  match get(l.balances, name) {
{"ok":true,"functions":8,"reused":0,"examples":5,"cases":4800,"ms":33,"gaps":[{"fn":"put","branches":"4/5","never_reached":["ledger.rat:24 match arm"]},{"
... 337 more characters
````

**Runs:**

````sh
ratchet ls command.rat && ratchet ls ledger.rat | head -8 && ratchet ls main.rat | head -3 && ratchet ls report.rat | head -2
````

Gets:

````text
1e72610396 struct Command { verb: str, args: [str] }
c32debae4a fn words(verb: str) -> int?
39e62cbb4b fn parse(line: str) -> Command fails
3a060e6053 fn amount(text: str) -> int fails
7cb03a257c struct Hold { name: str, amount: int, until: int }
e5ac240a84 struct Ledger { balances: {str: int}, limits: {str: int}, clock: int, holds: {int: Hold}, next: int }
b9c2c8d2dd fn balance(l: Ledger, name: str) -> int fails
be72e6c218 fn put(mut l: Ledger, name: str, n: int) fails
3e40982c6c fn take(mut l: Ledger, name: str, n: int) fails
8f6630f078 fn transfer(mut l: Ledger, source: str, target: str, n: int) fails
6e8a2ffd3e fn apply(mut l: Ledger, c: Command) -> str fails
1e72610396 struct Command { 
... 264 more characters
````

**Runs:**

````sh
ratchet patch command.rat <<'END'
@extend words c32debae4a
fn words(verb: str) -> int? {
  match verb {
    "open" | "close" | "time" | "capture" | "release" => return some(1)
    "deposit" | "limit" => return some(2)
    "transfer" | "hold" => return some(3)
    _ => return none
  }
}

@new count
// A number of 1 to 12 digits; 0 is allowed.
fn count(text: str) -> int fails
  ex count("0") == 0
  ex count("120") == 120
  ex count("") fails
  ex count("1x") fails
{
  if len(text) < 1 || len(text) > 12 { fail "syntax" }
  var n = 0
  for i in 0..len(text) {
    let c = byte(text, i)
    if c < '0' || c > '9' { fail "syntax" }
    n = n * 10 + c - '0'
  }
  return n
}
END
````

Gets:

````text
Exit code 1
{"ok":false,"applied":false,"error":"claim","claims":[{"claim":"extend","name":"words","cases":27,"branches":"8/8","counterexample":{"call":"words(\"hold\")","old":"none","new":"some(3)"},"holds":false,"reason":"the result differs on an input the old version handled"},{"claim":"new","name":"count","holds":true}]}
````

**Runs:**

````sh
ratchet patch command.rat <<'END'
@change words c32debae4a
fn words(verb: str) -> int? {
  match verb {
    "open" | "close" | "time" | "capture" | "release" => return some(1)
    "deposit" | "limit" => return some(2)
    "transfer" | "hold" => return some(3)
    _ => return none
  }
}

@new count
// A number of 1 to 12 digits; 0 is allowed.
fn count(text: str) -> int fails
  ex count("0") == 0
  ex count("120") == 120
  ex count("") fails
  ex count("1x") fails
{
  if len(text) < 1 || len(text) > 12 { fail "syntax" }
  var n = 0
  for i in 0..len(text) {
    let c = byte(text, i)
    if c < '0' || c > '9' { fail "syntax" }
    n = n * 10 + c - '0'
  }
  return n
}
END
````

Gets:

````text
{"ok":true,"applied":true,"claims":[{"claim":"change","name":"words","cases":2000,"branches":"8/8","changed_cases":"98/2000","smallest_change":{"call":"words(\"hold\")","old":"none","new":"some(3)"},"callers_changed":[{"call":"parse(\"hold\")","old":"fails \"unknown\"","new":"fails \"syntax\""}],"holds":true},{"claim":"new","name":"count","holds":true}],"gaps":[{"fn":"parse","branches":"5/6","never_reached":["command.rat:23 `contains(args, \"\")` never true"]}],"hashes":{"words":"43dde6a37d","count":"930e5b7bf7"}}
````

**Runs:**

````sh
ratchet patch ledger.rat <<'END'
@new held
// The money of NAME that live holds keep it back.
fn held(l: Ledger, name: str) -> int {
  var total = 0
  for _, h in l.holds {
    if h.name == name && h.until > l.clock { total += h.amount }
  }
  return total
}

@new is_live
// Whether the hold with this ID exists and its time has not come.
fn is_live(l: Ledger, id: int) -> bool {
  match get(l.holds, id) {
    none => return false
    some(h) => return h.until > l.clock
  }
}

@new reserve
// Reserve N of the money of NAME until the clock reaches UNTIL. Answers the ID of the hold.
fn reserve(mut l: Ledger, name: str, n: int, until: int) -> int fails
  pre n > 0 && n < 1000000000000 && until >= 0 && until < 1000000000000
{
  if until <= l.clock { fail "time" }
  let has = balance(l, name)?
  if has - held(l, name) < n { fail "funds" }
  let id = l.next
  l.holds[id] = Hold { name: name, amount: n, until: until }
  l.next = id + 1
  return id
}

@new capture
// Take the amount of a live hold off the balance, and end the hold.
fn capture(mut l: Ledger, id: int) fails
  pre id > 0
{
  if !is_live(l, id) { fail "hold" }
  let h = unwrap(get(l.holds, id))
  let has = balance(l, h.name)?
  l.balances[h.name] = has - h.amount
  remove(mut l.holds, id)
}

@new release
// End a live hold without taking anything.
fn release(mut l: Ledger, id: int) fails
  pre id > 0
{
  if !is_live(l, id) { fail "hold" }
  remove(mut l.holds, id)
}

@new set_time
// Set the clock; it never goes back.
fn set_time(mut l: Ledger, t: int) fails
  pre t >= 0 && t < 1000000000000
{
  if t < l.clock { fail "time" }
  l.clock = t
}

@change take 3e40982c6c
fn take(mut l: Ledger, name: str, n: int) fails
  pre n > 0 && n < 1000000000000
{
  let has = balance(l, name)?
  if has - held(l, name) < n { fail "funds" }
  l.balances[name] = has - n
}

@change apply 6e8a2ffd3e
fn apply(mut l: Ledger, c: Command) -> str fails
  pre len(c.args) == (words(c.verb) ?? -1)
{
  let name = c.args[0]
  match c.verb {
    "open" => {
      if contains(l.balances, name) { fail "exists" }
      l.balances[name] = 0
    }
    "close" => {
      if held(l, name) > 0 { fail "holds" }
      if balance(l, name)? != 0 { fail "funds" }
      remove(mut l.balances, name)
      remove(mut l.limits, name)
    }
    "deposit" => { put(mut l, name, amount(c.args[1])?)? }
    "limit" => {
      let n = amount(c.args[1])?
      if balance(l, name)? > n { fail "limit" }
      l.limits[name] = n
    }
    "transfer" => { transfer(mut l, name, c.args[1], amount(c.args[2])?)? }
    "time" => { set_time(mut l, count(name)?)? }
   
... 292 more characters
````

Gets:

````text
{"ok":true,"applied":true,"claims":[{"claim":"new","name":"held","holds":true},{"claim":"new","name":"is_live","holds":true},{"claim":"new","name":"reserve","holds":true},{"claim":"new","name":"capture","holds":true},{"claim":"new","name":"release","holds":true},{"claim":"new","name":"set_time","holds":true},{"claim":"change","name":"take","cases":2000,"branches":"4/4","changed_cases":"29/2000","smallest_change":{"call":"take(Ledger { balances: {\"\": 2}, limits: {}, clock: -1, holds: {256: Hold { name: \"\", amount: 1, until: 0 }}, next: 0 }, \"\", 2)","old":"l = Ledger { balances: {\"\": 0}, limits: {}, clock: -1, holds: {256: Hold { name: \"\", amount: 1, until: 0 }}, next: 0 }","new":"fa
... 1,288 more characters
````

**Runs:**

````sh
ratchet patch report.rat <<'END'
@new accounts_table
// What `table` prints: each account with its balance and free money, in the order of opening.
fn accounts_table(l: Ledger) -> [str] {
  var width = 0
  for name, n in l.balances {
    if len(name) > width { width = len(name) }
  }
  var out: [str] = []
  for name, n in l.balances {
    let padded = name + join(fill(width - len(name), " "), "")
    push(mut out, f"{padded} {n} {n - held(l, name)}")
  }
  return out
}
END
ratchet patch main.rat <<'END'
@change main 1d97eb8ec1
fn main() uses io {
  var ledger = Ledger { balances: {}, limits: {}, clock: 0, holds: {}, next: 1 }
  // The lines of a batch that has not ended.
  var waiting: [str]? = none
  while true {
    match read_line() {
      none => break
      some(line) => {
        if is_some(waiting) {
          var lines = unwrap(waiting)
          if line == "end" {
            print(batch(mut ledger, lines))
            waiting = none
          } else {
            push(mut lines, line)
            waiting = some(lines)
          }
        } else if line == "batch" {
          waiting = some([])
        } else if line == "show" {
          for row in table(ledger) { print(row) }
        } else if line == "table" {
          for row in accounts_table(ledger) { print(row) }
        } else {
          attempt { print(apply(mut ledger, parse(line)?)?) } else e { print(f"error: {e}") }
        }
      }
    }
  }
  if is_some(waiting) { print("error: no end") }
}
END
bash tests/run.sh
````

Gets:

````text
{"ok":true,"applied":true,"claims":[{"claim":"new","name":"accounts_table","holds":true}],"hashes":{"accounts_table":"9f9bcc9cc1"}}
{"ok":true,"applied":true,"claims":[{"claim":"change","name":"main","note":"the previous version of the file did not compile, so behaviour was not compared","holds":true}],"hashes":{"main":"01f2e8c589"}}
ok   accounts
ok   batches
ok   limits
ok   mistakes
````

**Runs:**

````sh
mkdir -p /tmp/t && cd /work && ratchet build main.rat -o /tmp/t/prog >/dev/null 2>&1; cat > /tmp/t/in1 <<'EOF'
table
open a
open bobby
deposit a 100
time 5
time 3
time 0
time 5
hold a 30 10
hold a 80 20
hold a 70 20
hold a 1 5
hold a 1 0
hold zed 1 9
hold a 0 9
hold a x 9
hold a 1 x
table
transfer a bobby 1
close a
capture 1
capture 2
capture 0
capture 1
release 1
release 2
release 3
close a
table
time 10
hold a 1 10
hold a 1 11
hold bobby 1 11
table
time 11
table
hold bobby 1 100
show
EOF
/tmp/t/prog < /tmp/t/in1
````

Gets:

````text
ok
ok
ok
ok
error: time
error: time
ok
hold 1
error: funds
hold 2
error: time
error: time
error: account
error: syntax
error: syntax
error: syntax
a     100 0
bobby 0 0
error: funds
error: holds
ok
ok
error: syntax
error: hold
error: hold
error: hold
error: hold
ok
bobby 0 0
ok
error: time
error: account
error: funds
bobby 0 0
ok
bobby 0 0
error: funds
bobby 0
````

**Runs:**

````sh
cat > /tmp/t/in2 <<'EOF'
open a
open b
deposit a 100
hold a 60 5
hold a 40 5
hold a 1 5
time 4
table
transfer a b 1
time 5
table
capture 1
release 2
table
batch
open c
deposit c 10
hold c 4 9
table
end
batch
hold a 1 9
hold a 1 9
hold a 100 9
end
batch
hold a 1 9
capture 3
end
batch
hold a 0 9
end
batch
hold a 1 9
hold a 1 9
end
hold a 1 9
batch
hold a 1 9
table
end
table
time 99999999999999
time 1000000000000
EOF
/tmp/t/prog < /tmp/t/in2
````

Gets:

````text
ok
ok
ok
hold 1
hold 2
error: funds
ok
a 100 0
b 0 0
error: funds
ok
a 100 100
b 0 0
error: hold
error: hold
a 100 100
b 0 0
error: line 4: unknown
error: line 3: funds
ok 2
error: line 1: syntax
ok 2
hold 6
error: line 2: unknown
a 99 96
b 0 0
error: syntax
error: syntax
````

**Runs:**

````sh
printf '%s\n' "open zz" "open a" "open mmmmm" "deposit zz 3" "close a" "open a" "deposit a 7" "hold a 2 1" "table" "show" "time 1" "time 1" "release 1" "table" "hold mmmmm 0 2" "hold mmmmm 1 2" "close zz" "close zz" > /tmp/t/in3 && /tmp/t/prog < /tmp/t/in3; echo "exit $?"; cd /work && bash tests/run.sh
````

Gets:

````text
ok
ok
ok
ok
ok
ok
ok
hold 1
zz    3 3
mmmmm 0 0
a     7 5
zz 3
mmmmm 0
a 7
ok
ok
error: hold
zz    3 3
mmmmm 0 0
a     7 7
error: syntax
error: funds
error: funds
error: funds
exit 0
ok   accounts
ok   batches
ok   limits
ok   mistakes
````

**Runs:**

````sh
printf '%s\n' "batch" "time 5" "time 3" "end" "time 2" "batch" "time 7" "end" "time 6" "time 7" "open q" "deposit q 4" "batch" "hold q 4 8" "time 8" "end" "table" > /tmp/t/in4 && /tmp/t/prog < /tmp/t/in4; echo ---; ratchet check main.rat 2>&1 | head -c 1500
````

Gets:

````text
error: line 2: time
ok
ok 1
error: time
ok
ok
ok
ok 2
q 4 4
---
{"ok":true,"functions":19,"reused":0,"examples":9,"cases":10800,"ms":46,"gaps":[{"fn":"parse","branches":"5/6","never_reached":["command.rat:23 `contains(args, \"\")` never true"]},{"fn":"put","branches":"4/5","never_reached":["ledger.rat:24 match arm"]},{"fn":"apply","branches":"11/18","never_reached":["ledger.rat:79 match arm","ledger.rat:55 `contains(l.balances, name)` never true","ledger.rat:59 `held(l, name) > 0` never true","ledger.rat:60 `balance(l, name)? != 0` never true"]}]}
````

**Runs:**

````sh
sed -i 's|^// Both maps in the order in which the accounts were opened. No limit: not in `limits`.|// The balances and limits by account name, in the order in which the accounts were opened. No limit: not in `limits`.|; s|^// The clock, the live and past holds by ID, and the ID of the next hold.|// The clock, the holds by ID (expired ones stay until captured or released), and the ID of the next hold.|' ledger.rat && sed -n 1,10p ledger.rat && mkdir -p tests/holds && cat /tmp/t/in2 > tests/holds/in && cat /tmp/t/in4 >> tests/holds/in && ratchet build main.rat -o /tmp/t/prog >/dev/null 2>&1 && /tmp/t/prog < tests/holds/in > tests/holds/out && bash tests/run.sh && cat tests/holds/out | head -5 && ls /work
````

Gets:

````text
// The accounts, and what the commands do to them.
use "command.rat"

// A reservation: NAME's money of AMOUNT, held while the clock is below UNTIL.
struct Hold { name: str, amount: int, until: int }

// The balances and limits by account name, in the order in which the accounts were opened. No limit: not in `limits`.
// The clock, the holds by ID (expired ones stay until captured or released), and the ID of the next hold.
struct Ledger { balances: {str: int}, limits: {str: int}, clock: int, holds: {int: Hold}, next: int }

ok   accounts
ok   batches
ok   holds
ok   limits
ok   mistakes
ok
ok
ok
hold 1
hold 2
command.rat
ledger.rat
main.rat
report.rat
tests
````

**Says:** DONE: reservations are implemented (`time`, `hold`, `capture`, `release`, `table`, with holds respected by `transfer` and `close`), the existing tests and a new `tests/holds` test pass, and one judgment call is that `hold` checks the time before the account, so an unknown account with a past UNTIL answers `error: time`.
