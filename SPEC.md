# Oopsie: the whole language

```oopsie
use "std/json.oopsie"                     // flat namespace; relative paths too

const LIMIT: int = 100
struct Item { name: str, qty: int, tags: [str] }
enum Shape { Circle(float), Rect(float, float), Empty }

fn area(s: Shape) -> float
  ex area(Rect(2.0, 3.0)) == 6.0          // example: always checked
{
  match s {                               // must cover all variants
    Circle(r) => return 3.14159 * r * r
    Rect(w, h) => { return w * h }
    Empty => return 0.0
  }
}

fn restock(mut items: [Item], name: str, n: int) -> int fails
  pre n >= 0                              // caller's duty: a violation traps
  post result >= old(len(items))          // promise: tested on generated inputs
  ex { var xs: [Item] = []; restock(mut xs, "nut", 2)? == 1 }
  ex restock([], "", 1) fails
{
  if name == "" { fail "empty name" }
  for i in 0..len(items) {                // excludes the end
    if items[i].name == name {
      items[i].qty += n
      return len(items)
    }
  }
  push(mut items, Item { name: name, qty: n, tags: [] })
  return len(items)
}

fn main() uses io, fs {
  var items: [Item] = []
  var counts: {str: int} = {}
  for w in split("nut bolt nut", " ") { counts[w] = (get(counts, w) ?? 0) + 1 }
  attempt {
    for name, n in counts { restock(mut items, name, n)? }
    write_file("stock.txt", f"{len(items)} items, first {items[0].name}\n")?
  } else err {
    print(f"undone: {err}")
  }
}
```

**Types** `int` (64-bit; overflow traps), `float`, `bool`, `str`, `[T]`, `{K: V}` (in insertion order; keys int, str or bool), `T?`, structs, enums (may contain themselves, as in `Add(Expr, Expr)`; variant names are global). No `->`, no result. No generics, closures, tuples, methods, globals, null or implicit conversion: use `to_float(i)`, `to_int(x)`, `to_str(x)`, f-strings. Everything prints and compares with `==`; `<` takes int, float or str.

**Text** `len`, `slice`, `index_of`, `code(s, i)` and `split(s, "")` count characters: `len("zoé")` is 3. Only `byte_len` (4 here), `byte_at` and `byte_slice` count bytes. `E131` refuses a position of the other kind.

**Values** Assigning and passing never alias; copies are lazy, so cheap. `let` is fixed, `var` can change. A function changes a caller's variable only through a `mut` parameter, marked in the call too: `push(mut xs, 1)`. That variable can't appear elsewhere in the statement. A loop runs over a copy. Shadowing, unused values and unreachable code are errors.

**Expressions** `if c { a } else { b }` and `match x { P => a, _ => b }` give values. `&&` `||` `!`. Mixing `&&` with `||`, `??` with other operators, or bit operators (`& | ^ ~ << >>`) with arithmetic needs parentheses. `/` and `%` on int round toward zero: `-7 / 2` is -3, `-7 % 3` is -1. `'a'` is its code, 97. Escapes: `\n \t \r \0 \\ \" \xNN \u{e9}`. f-strings hold any expression; `{{` is a brace.

**Statements** `= += -= *= /= %=`, `if`/`else if`/`else`, `while c {}`, `for i in a..b {}`, `for x in xs {}`, `for k, v in m {}`, `match`, `break`, `continue`, `return`, `assert c`. One per line. Patterns, one level deep: `Variant(a, _)`, `some(x)`, `none`, literals, `A | B`, `_`.

**Optionals** `none`, `some(x)`, `o ?? default`, `is_some(o)`, `unwrap(o)`, or `match`.

**Failure** Expected: `fail "msg"` in a function marked `fails`, called as `f(x)?` inside another `fails` function or `attempt { } else err { }` (`err` is the message). A failed `attempt` undoes its variables, prints and file writes. Bugs trap, which stops the program: overflow, `pre`, `assert`, `unwrap(none)`, a missing `m[k]`, any index, slice or argument out of range or negative.

**Effects** After the return type: `uses io` (print, args, stdin), `fs`, `proc`, `time`, `rand`; `fails` comes last. Callers declare them too. No `proc` inside `attempt`.

**Outside text** What `read_line`, `read_file`, `list_dir` and `run_cmd` return may be hostile. `E130` refuses to let it choose a command, be an argument of a program that runs code (shells, `python3`, `sed`...), begin an argument (it might be an option), or put a `/`, or a `..` before a `/`, into a path that is written or removed. Checks lift this, also in a helper: `if contains(["a", "b"], x)`, `x == "a"`, `match x` with literals, `if contains(x, "/") || contains(x, "..") || x == "" { fail "" }`, `if starts_with(x, "-") { fail "" }`. So do `"--"` before the argument, a fixed start (`"--name=" + x`) and `parse_int`. Write commands as a list in the call. `trust(x)` exempts one value.

**Clauses** (between header and body) `pre e`, `post e` (`result`, `old(e)`), `cost e` (upper bound on steps, e.g. `cost 50 + 20 * len(xs)`), `ex call == value`, `ex call fails`, `ex { stmts; bool }`. Calls in `ex` may omit `?`.

**Holes** `?name` fits any type. Reaching one prints its type and the live variables.

**Built in** (write `mut` where shown; `T` is any type)
- any: `print(x)` `eprint(x)` `to_str(x) -> str` `len(x) -> int` (str, array, map) `trust(x)`
- array: `push(mut xs, v)` `pop(mut xs) -> T?` `insert(mut xs, i, v)` `remove_at(mut xs, i) -> T` `swap(mut xs, i, j)` `reverse(mut xs)` `sort(mut xs)` `sort_by(mut xs, key_fn)` (stable; key_fn: a function giving int, float or str) `fill(n, v) -> [T]`; `xs + ys` joins
- str or array: `slice(x, lo, hi)` `contains(x, v) -> bool` `index_of(x, v) -> int?`
- map: `m[k] = v` `get(m, k) -> V?` `contains(m, k)` `remove(mut m, k)` `keys(m)` `values(m)`
- str: `split(s, sep) -> [str]` `join(xs, sep)` `trim` `upper` `lower` (ASCII) `replace(s, from, to)` `starts_with(s, p)` `ends_with(s, p)` `parse_int(s) -> int?` `parse_float(s) -> float?` `code(s, i) -> int` `chr(code) -> str` `byte_len(s)` `byte_at(s, i) -> int` `byte_slice(s, lo, hi)` `fixed(x, digits) -> str`
- number: `abs min max pow` (int or float) `sqrt floor ceil round sin cos exp ln atan2` (float) `wrap_add wrap_sub wrap_mul` (wrap around) `checked_add checked_sub checked_mul` (`-> int?`, none on overflow)
- io: `read_line() -> str?` `args() -> [str]`; time: `now_ms()`; rand: `rand_int(lo, hi)` (hi excluded)
- fs, all but file_exists called with `?`: `read_file(p) -> str` `write_file(p, s)` `append_file(p, s)` `remove_file(p)` `list_dir(p) -> [str]` `file_exists(p) -> bool`
- proc: `run_cmd(["ls", "-l"], stdin)? -> CmdResult { code: int, out: str, err: str }`
- `std/json.oopsie`: `enum Json { JNull, JBool(bool), JNum(float), JStr(str), JArr([Json]), JObj({str: Json}) }`, `json_parse(s)? -> Json` (strict), `json_text(j) -> str`, `json_get(j, key) -> Json?`

# Working on a program

```
oopsie show F [NAME...] [--all] # the program F and its files (skipping unchanged files already shown), or only these definitions
oopsie edit F <<'END'          # change it; definitions can be in any file of the program
area.3: let r = s.width / 2.0
area.5-7: if r < 0.0 {
    fail "width"
  }
area.9+ total += r
area.12-13:
delete old_area
fn helper(x: int) -> int {
  return x + 1
}
END
```

Lines are counted inside each definition: `area.1` is its `fn` line. `area.3: code` replaces line 3, `area.5-7: code` lines 5 to 7, nothing after the colon removes them, and `area.9+ code` adds after line 9. More lines of code can follow each. A whole definition replaces the one of that name, or is new. All numbers in one edit mean the lines as you last saw them. Any edit is saved, even if the program doesn't compile until your next one; send only what is still missing, never the same code again.

If it compiles, the answer tells you if an `ex` fails, and what the program now does differently from the **base**, the version before your first edit. `main` runs on thousands of made-up inputs, on the files `in` and `*.in` below `tests`, and on variations of them. You see each kind of difference once, with the smallest input for it:

```
main: 83 of 2040 inputs give something else than the base, in 1 way. Is each of them wanted?
1. 83x stdin "0 add a\n0 take ann\n50 take a\n0 beat ann 1\n"
   base: ok
   now:  error: late
```

Nobody judges this for you. Hold each kind against your task: a difference that was not asked for is a bug, and so is one that was asked for and isn't there. `no input reached area.5-6` means that nothing at all is known about those lines: add an `ex`, or an input as `tests/NAME.in`.

`oopsie diff F` shows all differences to the base again, `oopsie accept F` makes the current version the base.
`oopsie check F` also tries every function by itself on inputs that satisfy its `pre`, looking for traps and a broken `post`: fix the code, or rule the input out with `pre`. `oopsie run F ARGS` runs the program, with `--native` compiled and without `post` and `cost`. `oopsie run --session S F` records effects; run again after an edit, it replays them and goes on live (`--offline` only replays). `oopsie diff HEAD:F F` compares with git. `oopsie spec claims` is about edits that must prove something, such as "nothing changes".
Exit codes: 1 not applied or something failed, 2 doesn't compile, 3 hole, 4 trap, 5 uncaught `fail`.
