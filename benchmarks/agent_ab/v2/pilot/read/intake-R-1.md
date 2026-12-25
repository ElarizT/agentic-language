# intake-R-1

13 turns, 113 seconds, $0.0225. Long steps are shortened; all of it is in `intake-R-1/transcript.jsonl`.

**Runs:**

````sh
ls -la && find . -type f | head -100 && ratchet spec
````

Gets:

````text
total 28
drwxr-xr-x 3 root root 4096 Dec 24 21:24 .
drwxr-xr-x 3 root root 4096 Dec 24 21:24 ..
-rw-r--r-- 1 root root  256 Dec 24 21:24 fields.rat
-rw-r--r-- 1 root root  500 Dec 24 21:24 main.rat
-rw-r--r-- 1 root root 2208 Dec 24 21:24 order.rat
-rw-r--r-- 1 root root  328 Dec 24 21:24 store.rat
drwxr-xr-x 4 root root 4096 Dec 24 21:24 tests
./fields.rat
./tests/run.sh
./tests/orders/out
./tests/orders/before/orders/ann.txt
./tests/orders/after/orders/ann.txt
./tests/orders/after/orders/bob.txt
./tests/orders/in
./tests/refused/out
./tests/refused/before/orders/ann.txt
./tests/refused/after/orders/ann.txt
./tests/refused/in
./main.rat
./order.rat
./store.rat
# Ratchet: the whole language

... 2,334 more characters
````

**Runs:**

````sh
for f in main.rat fields.rat order.rat store.rat tests/run.sh; do echo "=== $f"; cat $f; done; for d in tests/orders tests/refused; do echo "=== $d"; for f in $(find $d -type f); do echo "--- $f"; cat $f; done; done
````

Gets:

````text
=== main.rat
// Reads orders from standard input, stores the good ones and answers each.
use "fields.rat"
use "order.rat"
use "store.rat"

fn main() uses io, fs {
  var good = 0
  var bad = 0
  while true {
    match read_line() {
      none => break
      some(line) => {
        attempt {
          store(check(fields(line)?)?)?
          good += 1
          print("ok")
        } else e {
          bad += 1
          print(f"error: {e}")
        }
      }
    }
  }
  print(f"{good} stored, {bad} refused")
}
=== fields.rat
// Splits a line into its fields. An order that can't be taken fails with the reason.

fn fields(line: str) -> [str] fails
  ex fields("a,b") == ["a", "b"]
  ex fields("\"a
... 2,334 more characters
````

**Runs:**

````sh
bash tests/run.sh; echo "exit $?"; ratchet ls main.rat; ratchet check main.rat | head -c 1500
````

Gets:

````text
ok   orders
ok   refused
exit 0
048598fcf0 fn main() uses io, fs
96e4e1a447 fn fields(line: str) -> [str] fails
d768ff9e3e const LETTERS: str = "abcdefghijklmnopqrstuvwxyz"
7e4a7e2d3a const DIGITS: str = "0123456789"
8fcaf8e55b struct Order { customer: str, item: str, quantity: int, date: str }
45d290c3a6 fn only(text: str, allowed: str) -> bool
e27f0002bd fn customer(text: str) -> str fails
407c027353 fn item(text: str) -> str fails
7714243b31 fn quantity(text: str) -> int fails
ef2bd123af fn days(year: int, month: int) -> int
e3f312ff0d fn date(text: str) -> str fails
fc8b5ba972 fn check(fields: [str]) -> Order fails
40cf28ccfe fn store(o: Order) uses fs fails
{"ok":true,"functions":10,"re
... 307 more characters
````

**Runs:**

````sh
cp -r . /tmp/orig-backup-ab 2>/dev/null; ratchet patch main.rat <<'END'
@change fields 96e4e1a447
fn fields(line: str) -> [str] fails
  ex fields("a,b") == ["a", "b"]
  ex fields("") == [""]
  ex fields("a,") == ["a", ""]
  ex fields("\"a\"") == ["a"]
  ex fields("\"\"") == [""]
  ex fields("\"a,b\",c") == ["a,b", "c"]
  ex fields("\"a\"\"b\"") == ["a\"b"]
  ex fields("\"a\"\"\"") == ["a\""]
  ex fields("\"a\",") == ["a", ""]
  ex fields("\"a\"b") fails
  ex fields("a\"b") fails
  ex fields("\"a") fails
  ex fields("\"a\"\"") fails
{
  var out: [str] = []
  var i = 0
  var more = true
  while more {
    var text = ""
    if i < len(line) && slice(line, i, i + 1) == "\"" {
      var j = i + 1
      var closed = false
      while !closed {
        if j >= len(line) { fail "quote" }
        if slice(line, j, j + 1) == "\"" {
          if j + 1 < len(line) && slice(line, j + 1, j + 2) == "\"" {
            text += "\""
            j += 2
          } else {
            closed = true
            j += 1
          }
        } else {
          text += slice(line, j, j + 1)
          j += 1
        }
      }
      if j < len(line) && slice(line, j, j + 1) != "," { fail "quote" }
      i = j
    } else {
      var j = i
      while j < len(line) && slice(line, j, j + 1) != "," {
        if slice(line, j, j + 1) == "\"" { fail "quote" }
        j += 1
      }
      text = slice(line, i, j)
      i = j
    }
    push(mut out, text)
    if i >= len(line) { more = false } else { i += 1 }
  }
  return out
}
END
echo "exit $?"
````

Gets:

````text
{"ok":true,"applied":true,"claims":[{"claim":"change","name":"fields","weakened":["removed: ex fields(\"\\\"a\\\"\") fails"],"cases":2000,"branches":"30/30","changed_cases":"106/2000","smallest_change":{"call":"fields(\"\\\"\\\"\")","old":"fails \"quote\"","new":"[\"\"]"},"holds":true}],"hashes":{"fields":"c927cf7051"}}
exit 0
````

**Runs:**

````sh
ratchet ls main.rat | grep -E "item|date"
````

Gets:

````text
8fcaf8e55b struct Order { customer: str, item: str, quantity: int, date: str }
407c027353 fn item(text: str) -> str fails
e3f312ff0d fn date(text: str) -> str fails
````

**Runs:**

````sh
ratchet patch main.rat <<'END'
@new chars
fn chars(text: str) -> int
  ex chars("tea") == 3
  ex chars("") == 0
  ex chars("é") == 1
{
  var n = 0
  for i in 0..len(text) {
    let b = byte(text, i)
    if b < 128 || b >= 192 { n += 1 }
  }
  return n
}
@change item 407c027353
fn item(text: str) -> str fails
  ex item("tea") == "tea"
  ex item("") fails
  ex item("abcdefghijklmnopqrstuvwxyz1234") == "abcdefghijklmnopqrstuvwxyz1234"
  ex item("abcdefghijklmnopqrstuvwxyz12345") fails
{
  if text == "" || chars(text) > 30 { fail "item" }
  return text
}
@extend date e3f312ff0d
fn date(text: str) -> str fails
  ex date("2024-02-29") == "2024-02-29"
  ex date("2023-02-29") fails
  ex date("29.02.2024") == "2024-02-29"
  ex date("01.12.2026") == "2026-12-01"
  ex date("29.02.2023") fails
  ex date("2.12.2026") fails
  ex date("01.1.2026") fails
  ex date("01.12.26") fails
  ex date("0a.12.2026") fails
  ex date("1.2.3.4") fails
  ex date("1.2") fails
  ex date("2024-2-9") fails
  ex date("2024.02.29") fails
{
  var iso = text
  if contains(text, ".") {
    let dots = split(text, ".")
    if len(dots) != 3 || len(dots[0]) != 2 || len(dots[1]) != 2 || len(dots[2]) != 4 { fail "date" }
    for p in dots { if !only(p, DIGITS) { fail "date" } }
    iso = dots[2] + "-" + dots[1] + "-" + dots[0]
  }
  let parts = split(iso, "-")
  if len(parts) != 3 || len(parts[0]) != 4 || len(parts[1]) != 2 || len(parts[2]) != 2 { fail "date" }
  for p in parts { if !only(p, DIGITS) { fail "date" } }
  let year = parse_int(parts[0]) ?? 0
  let month = parse_int(parts[1]) ?? 0
  let day = parse_int(parts[2]) ?? 0
  if year < 2000 || month < 1 || month > 12 || day < 1 || day > days(year, month) { fail "date" }
  return iso
}
END
echo "exit $?"; bash tests/run.sh; echo "run $?"
````

Gets:

````text
{"ok":false,"applied":false,"error":"claim","claims":[{"claim":"new","name":"chars","holds":true},{"claim":"change","name":"item","cases":2000,"branches":"6/6","changed_cases":"221/2000","smallest_change":{"call":"item(\"aaaaaaaaaaaaaaaaaaaaaaaaaa00000\")","old":"\"aaaaaaaaaaaaaaaaaaaaaaaaaa00000\"","new":"fails \"item\""},"callers_changed":[{"call":"check([\"a\", \"-)}=]]\\\"#-':\\\"]),]\\n/}}.-)}=]]\\\"#-':\\\"]),]\\n/}}.\", \"1\", \"9Ya\"])","old":"fails \"date\"","new":"fails \"item\""}],"holds":true},{"claim":"extend","name":"date","cases":16000,"branches":"52/61","never_reached":["order.rat:86 default used","order.rat:87 default used","order.rat:88 default used","order.rat:89 `month < 
... 540 more characters
````

**Runs:**

````sh
ratchet patch main.rat <<'END'
@new chars
fn chars(text: str) -> int
  ex chars("tea") == 3
  ex chars("") == 0
  ex chars("é") == 1
{
  var n = 0
  for i in 0..len(text) {
    let b = byte(text, i)
    if b < 128 || b >= 192 { n += 1 }
  }
  return n
}
@new dotted
fn dotted(text: str) -> str fails
  ex dotted("29.02.2024") == "2024-02-29"
  ex dotted("01.12.2026") == "2026-12-01"
  ex dotted("29.02.23") fails
  ex dotted("1.12.2026") fails
  ex dotted("01.1.2026") fails
  ex dotted("01.12.26") fails
  ex dotted("0a.12.2026") fails
  ex dotted("1.2") fails
  ex dotted("1.2.3.4") fails
{
  let parts = split(text, ".")
  if len(parts) != 3 || len(parts[0]) != 2 || len(parts[1]) != 2 || len(parts[2]) != 4 { fail "date" }
  for p in parts { if !only(p, DIGITS) { fail "date" } }
  return parts[2] + "-" + parts[1] + "-" + parts[0]
}
@change item 407c027353
fn item(text: str) -> str fails
  ex item("tea") == "tea"
  ex item("") fails
  ex item("abcdefghijklmnopqrstuvwxyz1234") == "abcdefghijklmnopqrstuvwxyz1234"
  ex item("abcdefghijklmnopqrstuvwxyz12345") fails
{
  if text == "" || chars(text) > 30 { fail "item" }
  return text
}
@extend date e3f312ff0d
fn date(text: str) -> str fails
  ex date("2024-02-29") == "2024-02-29"
  ex date("2023-02-29") fails
  ex date("29.02.2024") == "2024-02-29"
  ex date("01.12.2026") == "2026-12-01"
  ex date("29.02.2023") fails
  ex date("2.12.2026") fails
  ex date("01.1.2026") fails
  ex date("01.12.26") fails
  ex date("0a.12.2026") fails
  ex date("1.2.3.4") fails
  ex date("1.2") fails
  ex date("2024-2-9") fails
  ex date("2024.02.29") fails
{
  if contains(text, ".") { return date(dotted(text)?)? }
  let parts = split(text, "-")
  if len(parts) != 3 || len(parts[0]) != 4 || len(parts[1]) != 2 || len(parts[2]) != 2 { fail "date" }
  for p in parts { if !only(p, DIGITS) { fail "date" } }
  let year = parse_int(parts[0]) ?? 0
  let month = parse_int(parts[1]) ?? 0
  let day = parse_int(parts[2]) ?? 0
  if year < 2000 || month < 1 || month > 12 || day < 1 || day > days(year, month) { fail "date" }
  return text
}
END
echo "exit $?"; bash tests/run.sh; echo "run $?"
````

Gets:

````text
{"ok":true,"applied":true,"claims":[{"claim":"new","name":"chars","holds":true},{"claim":"new","name":"dotted","holds":true},{"claim":"change","name":"item","cases":2000,"branches":"6/6","changed_cases":"221/2000","smallest_change":{"call":"item(\"aaaaaaaaaaaaaaaaaaaaaaaaaa00000\")","old":"\"aaaaaaaaaaaaaaaaaaaaaaaaaa00000\"","new":"fails \"item\""},"callers_changed":[{"call":"check([\"a\", \"-)}=]]\\\"#-':\\\"]),]\\n/}}.-)}=]]\\\"#-':\\\"]),]\\n/}}.\", \"1\", \"9Ya\"])","old":"fails \"date\"","new":"fails \"item\""}],"holds":true},{"claim":"extend","name":"date","cases":2000,"branches":"38/50","never_reached":["order.rat:80 default used","order.rat:81 default used","order.rat:82 default use
... 826 more characters
````

**Runs:**

````sh
mkdir -p /tmp/t1 && cd /tmp/t1 && rm -rf orders && mkdir orders && ratchet build /work/main.rat -o /tmp/t1/prog >/tmp/t1/build.log 2>&1; echo "build $?"; cat /tmp/t1/build.log | head -5
E=$(printf 'é%.0s' $(seq 15)); E31=$(printf 'é%.0s' $(seq 31)); A30=$(printf 'a%.0s' $(seq 30)); A31=$(printf 'a%.0s' $(seq 31))
cat > /tmp/t1/in <<EOF
"ann",tea,2,2024-02-29
ann,"cups, plates",12,29.02.2024
ann,"a""b",1,2024-01-01
ann,"tea,2,2024-02-29
ann,"tea"x,2,2024-02-29
ann,te"a,2,2024-02-29
ann,tea,2,"2024-02-29"
"ann,tea,2,2024-02-29
ann,$A31,2,2024-02-29
ann,$A30,2,2024-02-29
ann,tea,2,29.02.2023
ann,"",2,2024-02-29
ann,tea,2,01.12.2026
ann,tea,2,1.12.2026
ann,"x
"",tea,2,2024-02-29
ann,"tea"
ann,"tea",2,"29.02.2024"
ann,$E,2,2024-02-29
ann,$E31,2,2024-02-29
ann,tea,"2",2024.02.29
ann,"""",2,2024-02-29
ann,"""x""",2,2024-02-29
ann,tea,0,2024-02-29
ann,a,b,c,d
EOF
./prog < in; echo "exit $?"; echo ---; cat orders/ann.txt
````

Gets:

````text
build 0
{"ok":true,"exe":"/tmp/t1/prog","bytes":59320,"ms":1114,"splits":["/work/main.rat:33"]}
ok
ok
ok
error: quote
error: quote
error: quote
ok
error: quote
error: item
ok
error: date
error: item
ok
error: date
error: quote
error: customer
error: fields
ok
ok
error: item
error: date
ok
ok
error: quantity
error: fields
10 stored, 15 refused
exit 0
---
2024-02-29 2 tea
2024-02-29 12 cups, plates
2024-01-01 1 a"b
2024-02-29 2 tea
2024-02-29 2 aaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
2026-12-01 2 tea
2024-02-29 2 tea
2024-02-29 2 ééééééééééééééé
2024-02-29 2 "
2024-02-29 2 "x"
````

**Says:** All the edge cases behave as specified. I'll add them as a regression test in `tests/` and run the full suite.

**Runs:**

````sh
mkdir -p tests/quotes/after/orders && cp /tmp/t1/in tests/quotes/in && (cd /tmp/t1 && ./prog < in > /tmp/t1/out) ; cp /tmp/t1/out tests/quotes/out && cp /tmp/t1/orders/ann.txt tests/quotes/after/orders/ann.txt && bash tests/run.sh; echo "run $?"; (cd /tmp && rm -rf /tmp/t2 && mkdir -p /tmp/t2/orders && cd /tmp/t2 && ratchet run --native /work/main.rat < /tmp/t1/in | tail -1)
````

Gets:

````text
ok   orders
FAIL quotes
1,3c1,3
< ok
< ok
< ok
---
> error: write_file orders/ann.txt: No such file or directory
> error: write_file orders/ann.txt: No such file or directory
> error: write_file orders/ann.txt: No such file or directory
7c7
< ok
---
> error: write_file orders/ann.txt: No such file or directory
10c10
< ok
---
> error: write_file orders/ann.txt: No such file or directory
13c13
< ok
---
> error: write_file orders/ann.txt: No such file or directory
18,19c18,19
< ok
< ok
---
> error: write_file orders/ann.txt: No such file or directory
> error: write_file orders/ann.txt: No such file or directory
22,23c22,23
< ok
< ok
---
> error: write_file orders/ann.txt: No such file or direct
... 163 more characters
````

**Says:** The new test failed only because its working folder had no `orders` directory. I'll give it an empty one and rerun.

**Runs:**

````sh
mkdir -p tests/quotes/before/orders && : > tests/quotes/before/orders/ann.txt && bash tests/run.sh; echo "run $?"
````

Gets:

````text
ok   orders
FAIL quotes
diff -r /work/tests/quotes//after/orders/ann.txt /tmp/tmp.poYUY4ce73/orders/ann.txt
11,20d10
< 2024-02-29 2 tea
< 2024-02-29 12 cups, plates
< 2024-01-01 1 a"b
< 2024-02-29 2 tea
< 2024-02-29 2 aaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
< 2026-12-01 2 tea
< 2024-02-29 2 tea
< 2024-02-29 2 ééééééééééééééé
< 2024-02-29 2 "
< 2024-02-29 2 "x"
ok   refused
run 1
````

**Says:** The expected file was copied from a folder that had already been appended to twice, so it holds 20 lines instead of 10. I'll regenerate it from a clean run.

**Runs:**

````sh
rm -rf /tmp/t3 && mkdir -p /tmp/t3/orders && (cd /tmp/t3 && /tmp/t1/prog < /tmp/t1/in >/dev/null) && cp /tmp/t3/orders/ann.txt tests/quotes/after/orders/ann.txt && wc -l tests/quotes/after/orders/ann.txt && bash tests/run.sh; echo "run $?"
````

Gets:

````text
10 tests/quotes/after/orders/ann.txt
ok   orders
ok   quotes
ok   refused
run 0
````

**Says:** All tests pass. Last, I'll confirm the checker is clean and see where the patches landed.

**Runs:**

````sh
ratchet check main.rat | head -c 600; echo; ls -la; grep -n "dotted\|chars\|quote" *.rat | head -20
````

Gets:

````text
{"ok":true,"functions":12,"reused":0,"examples":50,"cases":6600,"ms":14,"gaps":[{"fn":"quantity","branches":"6/7","never_reached":["order.rat:43 default used"]},{"fn":"date","branches":"20/26","never_reached":["order.rat:80 default used","order.rat:81 default used","order.rat:82 default used","order.rat:83 `year < 2000` never true"]}]}

total 32
drwxr-xr-x 4 root root 4096 Dec 24 21:26 .
drwxr-xr-x 3 root root 4096 Dec 24 21:24 ..
drwxr-xr-x 2 root root 4096 Dec 24 21:26 .ratchet
-rw-r--r-- 1 root root 1506 Dec 24 21:25 fields.rat
-rw-r--r-- 1 root root 1288 Dec 24 21:26 main.rat
-rw-r--r-- 1 root root 2796 Dec 24 21:26 order.rat
-rw-r--r-- 1 root root  328 Dec 24 21:24 store.rat
drwxr-xr-x 
... 970 more characters
````

**Says:** DONE: The program now handles quoted fields, the `DD.MM.YYYY` date form, and the 30-character item limit through `ratchet patch` claims, and the existing and new tests pass.
