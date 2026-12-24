# journal-R-2

15 turns, 131 seconds, $0.0234. Long steps are shortened; all of it is in `journal-R-2/transcript.jsonl`.

**Runs:**

````sh
ls -la && ls -la tests && ratchet spec 2>&1 | head -c 20000
````

Gets:

````text
total 28
drwxr-xr-x 3 root root 4096 Dec 24 21:40 .
drwxr-xr-x 3 root root 4096 Dec 24 21:40 ..
-rw-r--r-- 1 root root  891 Dec 24 21:40 change.rat
-rw-r--r-- 1 root root 1178 Dec 24 21:40 log.rat
-rw-r--r-- 1 root root 1872 Dec 24 21:40 main.rat
-rw-r--r-- 1 root root  817 Dec 24 21:40 state.rat
drwxr-xr-x 6 root root 4096 Dec 24 21:40 tests
total 28
drwxr-xr-x 6 root root 4096 Dec 24 21:40 .
drwxr-xr-x 3 root root 4096 Dec 24 21:40 ..
drwxr-xr-x 4 root root 4096 Dec 24 20:50 again
drwxr-xr-x 3 root root 4096 Dec 24 20:50 batches
drwxr-xr-x 4 root root 4096 Dec 24 20:50 damaged
-rw-r--r-- 1 root root  857 Dec 24 21:40 run.sh
drwxr-xr-x 3 root root 4096 Dec 24 20:50 values
# Ratchet: the who
... 2,334 more characters
````

**Runs:**

````sh
for f in *.rat; do echo "=== $f"; cat $f; done; echo; cat tests/run.sh; find tests -type f | head -100
````

Gets:

````text
=== change.rat
// One line of the file: `set KEY VALUE`, where the value can have spaces, or `del KEY`.

// `value`: none if the key is deleted.
struct Change { key: str, value: str? }

fn parse(line: str) -> Change fails
  ex parse("set a b c") == Change { key: "a", value: some("b c") }
  ex parse("del a") == Change { key: "a", value: none }
  ex parse("set a") fails
{
  if starts_with(line, "set ") {
    let rest = slice(line, 4, len(line))
    let gap = index_of(rest, " ") ?? 0
    if gap > 0 { return Change { key: slice(rest, 0, gap), value: some(slice(rest, gap + 1, len(rest))) } }
  }
  if starts_with(line, "del ") {
    let key = slice(line, 4, len(line))
    if key != "" && !contains
... 2,334 more characters
````

**Runs:**

````sh
cd /work/tests && for t in damaged again values batches; do echo "=== $t"; for f in $(find $t -type f | sort); do echo "--- $f"; cat -A $f; done; done; cd .. && bash tests/run.sh
````

Gets:

````text
=== damaged
--- damaged/after/data.log
set a 1$
commit 2$
--- damaged/before/data.log
set a 1$
commit 2$
--- damaged/in
list$
set a 5$
--- damaged/out
error: damaged$
=== again
--- again/after/data.log
set a 1$
commit 1$
set b x y$
del a$
commit 2$
set a 5$
commit 1$
--- again/before/data.log
set a 1$
commit 1$
set b x y$
del a$
commit 2$
--- again/in
list$
set a 5$
list$
--- again/out
b = x y$
1 keys$
ok$
a = 5$
b = x y$
2 keys$
=== values
--- values/after/data.log
set a 1$
commit 1$
set b two words$
commit 1$
set a 3$
commit 1$
del b$
commit 1$
--- values/in
set a 1$
set b two words$
get a$
get b$
get c$
set a 3$
del b$
del b$
list$
set a$
set  x$
del$
fly$
--- values/out
ok$
ok$
= 1$
= tw
... 449 more characters
````

**Runs:**

````sh
ratchet ls log.rat; ratchet ls main.rat; ratchet check log.rat 2>&1 | head -c 1500; echo; ratchet patch --help 2>&1 | head -30
````

Gets:

````text
fbe74b396c const FILE: str = "data.log"
771b23e491 fn read_log(content: str) -> [[Change]] fails
4d479143bb fn load() -> [[Change]] uses fs fails
2c1c8bccb1 fn write_batch(batch: [Change]) uses fs fails
6be6bd522d struct Change { key: str, value: str? }
71f82132aa fn parse(line: str) -> Change fails
2b0dab1b1c fn text(c: Change) -> str
bf1009955c fn commit(state: {str: str}, lines: [str]) -> {str: str} uses fs fails
d73944a0f4 fn look(state: {str: str}, line: str) -> [str]?
4b8b4e7ef9 fn main() uses io, fs
6be6bd522d struct Change { key: str, value: str? }
71f82132aa fn parse(line: str) -> Change fails
2b0dab1b1c fn text(c: Change) -> str
fbe74b396c const FILE: str = "data.log"
771b23e491 fn
... 2,333 more characters
````

**Runs:**

````sh
mkdir -p /tmp/orig_backup && cp -r *.rat tests /tmp/orig_backup/ && ratchet patch log.rat <<'END'
@new complete_len
// The length of the text up to the end of its last complete batch. Lines are complete with their
// line end; a complete line that is wrong, or a complete batch that does not apply, fails. What
// comes after the returned length is the incomplete batch.
fn complete_len(content: str) -> int fails
  ex complete_len("") == 0
  ex complete_len("set a 1\n") == 0
  ex complete_len("set a 1\ncommit 1\nset b") == 17
  ex complete_len("set a 1\ncommit 1\nset b 2\ncommit 1") == 17
  ex complete_len("set a 1\ncommit 2\n") fails
  ex complete_len("del a\n") fails
{
  var lines = split(content, "\n")
  pop(mut lines)
  var state: {str: str} = {}
  var batch: [Change] = []
  var pos = 0
  var good = 0
  for line in lines {
    pos += len(line) + 1
    if starts_with(line, "commit ") {
      if len(batch) == 0 || line != f"commit {len(batch)}" { fail "damaged" }
      state = apply(state, batch)?
      batch = []
      good = pos
    } else {
      attempt { push(mut batch, parse(line)?) } else _ { fail "damaged" }
    }
  }
  let rest = apply(state, batch)?
  return good
}
END
echo "exit $?"; ratchet check log.rat 2>&1 | head -c 2000
````

Gets:

````text
{"ok":false,"applied":false,"error":"compile","errors":[{"code":"E100","at":"complete_len line 19","msg":"unknown function `apply`","src":"state = apply(state, batch)?","fn":"complete_len"},{"code":"E100","at":"complete_len line 26","msg":"unknown function `apply`","src":"let rest = apply(state, batch)?","fn":"complete_len"}]}
exit 2
{"ok":true,"functions":5,"reused":0,"examples":6,"cases":3000,"ms":6,"gaps":[{"fn":"read_log","branches":"11/13","never_reached":["log.rat:13 default used","log.rat:18 `len(batch) == 0` never true"]}]}
````

**Runs:**

````sh
sed -i 's|^use "change.rat"$|use "change.rat"\nuse "state.rat"|' log.rat && head -4 log.rat && ratchet patch log.rat <<'END'
@new complete_len
// The length of the text up to the end of its last complete batch. Lines are complete with their
// line end; a complete line that is wrong, or a complete batch that does not apply, fails. What
// comes after the returned length is the incomplete batch.
fn complete_len(content: str) -> int fails
  ex complete_len("") == 0
  ex complete_len("set a 1\n") == 0
  ex complete_len("set a 1\ncommit 1\nset b") == 17
  ex complete_len("set a 1\ncommit 1\nset b 2\ncommit 1") == 17
  ex complete_len("set a 1\ncommit 2\n") fails
  ex complete_len("del a\n") fails
{
  var lines = split(content, "\n")
  pop(mut lines)
  var state: {str: str} = {}
  var batch: [Change] = []
  var pos = 0
  var good = 0
  for line in lines {
    pos += len(line) + 1
    if starts_with(line, "commit ") {
      if len(batch) == 0 || line != f"commit {len(batch)}" { fail "damaged" }
      state = apply(state, batch)?
      batch = []
      good = pos
    } else {
      attempt { push(mut batch, parse(line)?) } else _ { fail "damaged" }
    }
  }
  let rest = apply(state, batch)?
  return good
}
END
echo "exit $?"; ratchet check log.rat 2>&1 | head -c 2000
````

Gets:

````text
// The file: the lines of a batch, then `commit N`, where N is the number of these lines.
use "change.rat"
use "state.rat"

{"ok":true,"applied":true,"claims":[{"claim":"new","name":"complete_len","holds":true}],"gaps":[{"fn":"complete_len","branches":"7/8","never_reached":["log.rat:61 `len(batch) == 0` never true"]}],"hashes":{"complete_len":"a2c17679d8"}}
exit 0
{"ok":true,"functions":8,"reused":0,"examples":14,"cases":4800,"ms":14,"gaps":[{"fn":"read_log","branches":"11/13","never_reached":["log.rat:14 default used","log.rat:19 `len(batch) == 0` never true"]},{"fn":"complete_len","branches":"7/8","never_reached":["log.rat:61 `len(batch) == 0` never true"]},{"fn":"rows","branches":"1/2","n
... 46 more characters
````

**Runs:**

````sh
ratchet patch log.rat <<'END'
@change load 4d479143bb
// The batches of the file. An incomplete batch at its end is cut off, and the number of complete
// batches is printed as `recovered N`.
fn load() -> [[Change]] uses io, fs fails {
  if !file_exists(FILE) { return [] }
  let text = read_file(FILE)?
  let keep = complete_len(text)?
  let batches = read_log(slice(text, 0, keep))?
  if keep < len(text) {
    write_file(FILE, slice(text, 0, keep))?
    print(f"recovered {len(batches)}")
  }
  return batches
}
END
echo "exit $?"; ratchet check log.rat 2>&1 | head -c 1000; ratchet check main.rat 2>&1 | head -c 1000
````

Gets:

````text
{"ok":true,"applied":true,"claims":[{"claim":"change","name":"load","weakened":["added: uses io"],"cases":2000,"branches":"6/6","changed_cases":"914/2000","smallest_change":{"call":"load()","old":"fails \"damaged\"","new":"[]; [\"write_file\",\"data.log\",\"\"]; [\"print\",\"recovered 0\"]"},"holds":true}],"hashes":{"load":"b62688dc45"}}
exit 0
{"ok":true,"functions":8,"reused":0,"examples":14,"cases":4800,"ms":14,"gaps":[{"fn":"read_log","branches":"11/13","never_reached":["log.rat:14 default used","log.rat:19 `len(batch) == 0` never true"]},{"fn":"complete_len","branches":"7/8","never_reached":["log.rat:70 `len(batch) == 0` never true"]},{"fn":"rows","branches":"1/2","never_reached":["stat
... 407 more characters
````

**Runs:**

````sh
bash tests/run.sh; echo "rc=$?"; cat /tmp/orig_backup/log.rat | head -3 >/dev/null; diff /tmp/orig_backup/main.rat main.rat && echo main-same; diff /tmp/orig_backup/state.rat state.rat && echo state-same; diff /tmp/orig_backup/change.rat change.rat && echo change-same
````

Gets:

````text
ok   again
ok   batches
ok   damaged
ok   values
rc=0
main-same
state-same
change-same
````

**Runs:**

````sh
mkdir -p /tmp/t/new /tmp/t/old && cd /tmp/t && cp /work/*.rat new/ && cp /tmp/orig_backup/*.rat old/ && (cd new && ratchet build main.rat -o /tmp/t/prog_new) && (cd old && ratchet build main.rat -o /tmp/t/prog_old) && cat > /tmp/t/gen.sh <<'EOF'
#!/bin/bash
# builds a complete data.log in $1 using the old program
d=$1; mkdir -p $d; cd $d; rm -f data.log
printf 'set a 1\nset b two words\nget a\n' | /tmp/t/prog_old >/dev/null
printf 'begin\nset a 1\nset b two words\ndel a\nset c x\nend\nset d 4\nbegin\nset e 5\nset e 6\nend\ndel b\nset zz 9\n' | /tmp/t/prog_old > /dev/null
cat data.log
EOF
chmod +x /tmp/t/gen.sh && /tmp/t/gen.sh /tmp/t/gen && cat -A /tmp/t/gen/data.log
````

Gets:

````text
{"ok":true,"exe":"/tmp/t/prog_new","bytes":80728,"ms":1310,"splits":["main.rat:12","log.rat:46","state.rat:27"]}
{"ok":true,"exe":"/tmp/t/prog_old","bytes":76600,"ms":1624,"splits":["main.rat:12","log.rat:36","state.rat:27"]}
set a 1
commit 1
set b two words
commit 1
set a 1
set b two words
del a
set c x
commit 4
set d 4
commit 1
set e 5
set e 6
commit 2
del b
commit 1
set zz 9
commit 1
set a 1$
commit 1$
set b two words$
commit 1$
set a 1$
set b two words$
del a$
set c x$
commit 4$
set d 4$
commit 1$
set e 5$
set e 6$
commit 2$
del b$
commit 1$
set zz 9$
commit 1$
````

**Runs:**

````sh
cat > /tmp/t/trunc.sh <<'EOF'
#!/bin/bash
# For every prefix of the complete file $1, check recovery of prog_new against prog_old on the last complete boundary.
F=$1; IN=$(printf 'list\nset q 1\nget q\nlist\nset a 9\n')
W=/tmp/t/w; rm -rf $W; mkdir -p $W/exp
total=$(wc -c < $F)
bounds=$(LC_ALL=C awk 'BEGIN{off=0} { off+=length($0)+1; if ($0 ~ /^commit /) print off }' $F)
fails=0; n=0
for ((k=0; k<=total; k++)); do
  # boundary b = largest bound <= k (or 0), count N
  b=0; N=0
  for x in $bounds; do if (( x <= k )); then b=$x; N=$((N+1)); fi; done
  head -c $k $F > $W/data.log
  (cd $W && printf "$IN" | /tmp/t/prog_new > $W/out 2>&1)
  # expected
  head -c $b $F > $W/exp/data.log
  (cd $W/exp && printf "$IN" | /tmp/t/prog_old > $W/exp_out 2>&1)
  if (( b != k )); then echo "recovered $N" > $W/exp_hdr; else : > $W/exp_hdr; fi
  cat $W/exp_hdr $W/exp_out > $W/exp_full
  if ! cmp -s $W/out $W/exp_full || ! cmp -s $W/data.log $W/exp/data.log; then
     fails=$((fails+1)); if (( fails <= 5 )); then echo "MISMATCH k=$k b=$b N=$N"; diff $W/out $W/exp_full | head; fi
  fi
  n=$((n+1))
done
echo "checked $n prefixes, $fails mismatches"
EOF
chmod +x /tmp/t/trunc.sh && time /tmp/t/trunc.sh /tmp/t/gen/data.log
````

Gets:

````text
checked 165 prefixes, 0 mismatches

real	0m4.333s
user	0m2.083s
sys	0m0.992s
````

**Runs:**

````sh
cd /tmp/t && run(){ # $1 = name, $2 = file content printf format
  d=/tmp/t/case_$1; rm -rf $d; mkdir -p $d; printf "$2" > $d/data.log
  (cd $d && printf 'list\nset n 1\nlist\n' | /tmp/t/prog_new > out 2>&1; echo "rc=$?" >> out)
  echo "== $1 (rc in out)"; cat $d/out; echo "-- file:"; cat -A $d/data.log; echo; }
run bad_line 'set a 1\nxyz\nset b'
run del_missing 'set a 1\ncommit 1\ndel zz\n'
run bad_count 'set a 1\ncommit 2\nset b'
run commit_nonl 'set a 1\ncommit 1'
run only_partial 'set a 1'
run lone_partial_line 'set a 1\ncommit 1\nset b 2\ncommit 1\nset c'
run blank_line 'set a 1\ncommit 1\n\n'
run blank_tail 'set a 1\ncommit 1\n'
run empty ''
run incomplete_ok_then_damaged_tail 'set a 1\ncommit 1\nset b 2\n'
run nul_tail 'set a 1\ncommit 1\nab\000\377'
run commit_zero 'commit 0\nset a'
run dup_key_del 'set a 1\ndel a\ndel a\n'
run valid_then_inc_with_begin 'set a 1\ncommit 1\nbegin\n'
````

Gets:

````text
== bad_line (rc in out)
error: damaged
rc=0
-- file:
set a 1$
xyz$
set b
== del_missing (rc in out)
error: damaged
rc=0
-- file:
set a 1$
commit 1$
del zz$

== bad_count (rc in out)
error: damaged
rc=0
-- file:
set a 1$
commit 2$
set b
== commit_nonl (rc in out)
recovered 0
0 keys
ok
n = 1
1 keys
rc=0
-- file:
set n 1$
commit 1$

== only_partial (rc in out)
recovered 0
0 keys
ok
n = 1
1 keys
rc=0
-- file:
set n 1$
commit 1$

== lone_partial_line (rc in out)
recovered 2
a = 1
b = 2
2 keys
ok
a = 1
b = 2
n = 1
3 keys
rc=0
-- file:
set a 1$
commit 1$
set b 2$
commit 1$
set n 1$
commit 1$

== blank_line (rc in out)
error: damaged
rc=0
-- file:
set a 1$
commit 1$
$

== blank_tail (rc in out)
a = 
... 680 more characters
````

**Runs:**

````sh
cd /work/tests && mk(){ # name, before-content, input, expected-out, after-content
  mkdir -p $1/before $1/after; printf "$2" > $1/before/data.log; printf "$3" > $1/in; printf "$4" > $1/out
  [ -n "$5" ] && printf "$5" > $1/after/data.log || cp $1/before/data.log $1/after/data.log; }
mk recover_partial_line 'set a 1\ncommit 1\nset b 2\ndel a\nset c' 'list\nset n 1\n' 'recovered 1\na = 1\n1 keys\nok\n' 'set a 1\ncommit 1\nset n 1\ncommit 1\n'
mk recover_batch 'set a 1\ncommit 1\nset b 2\ndel a\n' 'list\n' 'recovered 1\na = 1\n1 keys\n' 'set a 1\ncommit 1\n'
mk recover_commit_partial 'set a 1\ncommit 1\nset b 2\ncommit 1' 'get b\n' 'recovered 1\nnone\n' 'set a 1\ncommit 1\n'
mk recover_nothing_complete 'set a 1' 'list\n' 'recovered 0\n0 keys\n' ''
mk damaged_inner_line 'set a 1\nxyz\nset b' 'list\n' 'error: damaged\n'
mk damaged_bad_count 'set a 1\ncommit 2\nset b' 'list\n' 'error: damaged\n'
mk damaged_missing_key 'set a 1\ncommit 1\ndel zz\n' 'list\n' 'error: damaged\n'
cd .. && bash tests/run.sh; echo rc=$?
````

Gets:

````text
ok   again
ok   batches
ok   damaged
ok   damaged_bad_count
ok   damaged_inner_line
ok   damaged_missing_key
ok   recover_batch
ok   recover_commit_partial
FAIL recover_nothing_complete
diff -r /work/tests/recover_nothing_complete//after/data.log /tmp/tmp.UsSE86jFGc/data.log
1d0
< set a 1
\ No newline at end of file
ok   recover_partial_line
ok   values
rc=1
````

**Runs:**

````sh
: > tests/recover_nothing_complete/after/data.log && bash tests/run.sh; echo rc=$?; cd /tmp/t && /tmp/t/trunc.sh /tmp/t/gen/data.log
````

Gets:

````text
ok   again
ok   batches
ok   damaged
ok   damaged_bad_count
ok   damaged_inner_line
ok   damaged_missing_key
ok   recover_batch
ok   recover_commit_partial
ok   recover_nothing_complete
ok   recover_partial_line
ok   values
rc=0
checked 165 prefixes, 0 mismatches
````

**Runs:**

````sh
ls -la && sed -n 1,5p log.rat && grep -n "fn " log.rat
````

Gets:

````text
total 32
drwxr-xr-x  4 root root 4096 Dec 24 21:41 .
drwxr-xr-x  3 root root 4096 Dec 24 21:40 ..
drwxr-xr-x  2 root root 4096 Dec 24 21:41 .ratchet
-rw-r--r--  1 root root  891 Dec 24 21:40 change.rat
-rw-r--r--  1 root root 2616 Dec 24 21:41 log.rat
-rw-r--r--  1 root root 1872 Dec 24 21:40 main.rat
-rw-r--r--  1 root root  817 Dec 24 21:40 state.rat
drwxr-xr-x 13 root root 4096 Dec 24 21:42 tests
// The file: the lines of a batch, then `commit N`, where N is the number of these lines.
use "change.rat"
use "state.rat"

const FILE: str = "data.log"
8:fn read_log(content: str) -> [[Change]] fails
32:fn load() -> [[Change]] uses io, fs fails {
44:fn write_batch(batch: [Change]) uses fs fails 
... 47 more characters
````

**Says:** DONE: The program now recovers from a torn `data.log`: `load` cuts an incomplete trailing batch, prints `recovered N`, and otherwise answers `error: damaged` without changing the file, with the new `complete_len` in `log.rat` and `load` patched via `@change`.
