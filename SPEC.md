# Ratchet: the whole language

```ratchet
use "std/json.rat"                        // flat namespace; relative paths work too

const LIMIT: int = 100
struct Item { name: str, qty: int, tags: [str] }
enum Shape { Circle(float), Rect(float, float), Empty }

fn area(s: Shape) -> float
  ex area(Rect(2.0, 3.0)) == 6.0          // example: always checked
{
  match s {                               // must cover every variant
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
  for i in 0..len(items) {                // 0..n excludes n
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

**Types** `int` (64-bit; overflow traps), `float`, `bool`, `str` (bytes), `[T]`, `{K: V}` (keeps insertion order; keys int, str or bool), `T?`, structs, enums (which may contain themselves, as in `Add(Expr, Expr)`). A function without `->` returns nothing. No generics, closures, tuples, methods, globals or null. No implicit conversion: `to_float(i)`, `to_int(x)`, `to_str(x)`, f-strings. Conditions are `bool`. `7 / 2` is 3. Every type prints and compares with `==`; `<` works on int, float and str.

**Values** Everything is a value: assigning or passing never aliases, and copies are lazy, so pass big arrays freely. `let` is fixed, `var` can change. A function changes a caller's variable only through a `mut` parameter, and the call says so: `push(mut xs, 1)`. That variable can't be used elsewhere in the same statement. Shadowing is an error.

**Expressions** `if c { a } else { b }` and `match x { P => a, _ => b }` give values. `&&` `||` `!`. Mixing `&&` with `||`, `??` with other operators, or bit operators (`& | ^ ~ << >>`) with arithmetic needs parentheses. `'a'` is the byte 97. f-strings hold any expression; `{{` is a brace.

**Statements** `= += -= *= /= %=`, `if`/`else if`/`else`, `while c {}`, `for i in a..b {}`, `for x in xs {}`, `for k, v in m {}`, `match`, `break`, `continue`, `return`, `assert c`. One per line. Patterns: `Variant(a, _)`, `some(x)`, `none`, literals, `A | B`, `_`; one level deep.

**Optionals** `none`, `some(x)`, `o ?? default`, `is_some(o)`, `unwrap(o)`, or `match`. `m[k]` traps when the key is missing; `get(m, k)` returns `V?`.

**Failure** Expected failure: `fail "msg"` in a function marked `fails`. Call it as `f(x)?`, inside another `fails` function or an `attempt { } else err { }` (`err` is the message). A failed `attempt` undoes everything it did: variables, prints and file writes. Bugs (index, overflow, `pre`, `assert`, `unwrap`) trap: the program stops and nothing catches them.

**Effects** Declared after the return type: `uses io` (print, args, stdin), `fs`, `proc`, `time`, `rand`; `fails` comes last. Callers must declare them too. No `proc` inside `attempt`.

**Outside text** Someone else may have written what `read_line`, `read_file`, `list_dir` and `run_cmd` return. The compiler follows it and refuses (`E130`) to let it choose a command, be an argument of a shell or interpreter, begin any argument (it might be an option), or bring a `/` into a path to write or remove. Ordinary checks lift this: `if contains(["a", "b"], x)`, `x == "a"`, `match x` with literals, `if contains(x, "/") { fail "..." }`, `if starts_with(x, "-") { fail "..." }`, also in a helper function. So do `"--"` before the argument, a fixed start (`"--name=" + x`) and `parse_int`. Write the command as a list in the call. `trust(x)` exempts one value.

**Clauses** go between the header and the body, in any order: `pre e`, `post e` (`result`, `old(e)`), `cost e` (upper bound on steps, e.g. `cost 50 + 20 * len(xs)`), `ex call == value`, `ex call fails`, `ex { stmts; bool }`. Calls in `ex` may leave out the `?`.

**Holes** `?name` fits any type. Running into one prints its type and the live variables as JSON.

**Built in** (write `mut` where shown; `T` is any type)
- any: `print(x)` `eprint(x)` `to_str(x) -> str` `len(x) -> int` (str, array, map)
- array: `push(mut xs, v)` `pop(mut xs) -> T?` `insert(mut xs, i, v)` `remove_at(mut xs, i) -> T` `swap(mut xs, i, j)` `reverse(mut xs)` `sort(mut xs)` `sort_by(mut xs, key_fn)` (stable; key_fn is a named function returning int, float or str) `fill(n, v) -> [T]`; `xs + ys` joins
- str or array: `slice(x, lo, hi)` `contains(x, v) -> bool` `index_of(x, v) -> int?`
- map: `m[k] = v` `get(m, k) -> V?` `contains(m, k)` `remove(mut m, k)` `keys(m)` `values(m)`
- str: `split(s, sep) -> [str]` `join(xs, sep)` `trim` `upper` `lower` `replace(s, from, to)` `starts_with(s, p)` `ends_with(s, p)` `parse_int(s) -> int?` `parse_float(s) -> float?` `byte(s, i) -> int` `chr(b) -> str` `fixed(x, digits) -> str`
- number: `abs min max pow` (int or float) `sqrt floor ceil round sin cos exp ln atan2` (float) `wrap_add wrap_sub wrap_mul` (int, wrap around) `checked_add checked_sub checked_mul` (`-> int?`, none on overflow)
- any: `trust(x)` is `x` (see Outside text)
- io: `read_line() -> str?` `args() -> [str]`; time: `now_ms()`; rand: `rand_int(lo, hi)` (hi excluded)
- fs, all but file_exists called with `?`: `read_file(p) -> str` `write_file(p, s)` `append_file(p, s)` `remove_file(p)` `list_dir(p) -> [str]` `file_exists(p) -> bool`
- proc: `run_cmd(["ls", "-l"], stdin)? -> CmdResult { code: int, out: str, err: str }`
- `std/json.rat`: `enum Json { JNull, JBool(bool), JNum(float), JStr(str), JArr([Json]), JObj({str: Json}) }`, `json_parse(s)? -> Json`, `json_text(j) -> str`, `json_get(j, key) -> Json?`

# Working on a program

`ratchet check F` types it, runs every `ex`, and calls every function on generated inputs that satisfy `pre`, looking for traps and broken `post`. Fix a reported input in the code, or rule it out with `pre`. `"ok": true` can come with `warnings` (arithmetic that overflows on huge inputs) and `gaps` (branches no input reached). `ratchet run F ARGS` runs it, `run --native F ARGS` compiles first. `ratchet fix F` applies the mechanical corrections in compile errors. All output is JSON.

Native code splits long `for` loops across cores by itself; results, failures and traps stay the same. The body must have no effects or `return`, and may change outside variables only by `push`, `+=`, `-=`, `x = max(x, v)`, `min`, `seen = true` or, in `for i in a..b`, `xs[i] = v`, without reading them elsewhere. Float `+=` doesn't qualify: push the parts, then add. `ratchet build F` lists the `splits`.

Change existing code with a claim about what the edit does. The toolchain tests the claim against the old version and rejects the edit with a counterexample if it is false.

```
ratchet ls F              # hash and signature of every definition
ratchet ctx F NAME        # the source of NAME, its hash, and what it depends on
ratchet patch F <<'END'
@same area 3f2a9c01de
fn area(s: Shape) -> float ...whole new definition...
@new helper
fn helper() -> int ...
END
```

| claim | passes only if |
|---|---|
| `@new name` | it did not exist; its examples and contracts hold |
| `@same name hash` | same results and effects on every tested input |
| `@faster name hash` | same, and at most 0.95 of the steps |
| `@extend name hash` | same wherever the old version succeeded; may differ where it trapped, failed or had a hole |
| `@fix name hash` | it adds an `ex` that the old version fails |
| `@change name hash` | anything, including new signature; differences are reported |
| `@delete name hash` | nothing uses it any more |

Every claim but `@change` also refuses to drop or loosen an existing `post`, `ex`, `cost`, `pre`, or effect list, or to add a `trust(...)`. If no input reaches an edited line, the claim is refused as `untested`: add an `ex` that reaches it (`--untested` accepts it anyway). Several edits in one patch apply together or not at all. If the hash is stale, the reply has the current source. A definition that doesn't compile can only be replaced with `@change`.

`ratchet run --session S F` records every effect. After an edit, the same command replays what already happened and goes on live from there, so nothing expensive runs twice. `--offline` only replays; `--fork N` keeps the first N effects. `ratchet diff HEAD:F F` lists what changed in behaviour.
