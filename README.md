# Oopsie

A programming language for AI agents. After every edit, the toolchain tells the agent **what the program now does differently**, each kind of difference once, with the smallest input that shows it. Where nothing may change, an edit can be a **claim** that is tested and refused if it is false.

The name is what it catches. Until December 2026 it was called Ratchet, and the [benchmark records](benchmarks/agent_ab/README.md) still call it that. Files that end in `.rat` still work.

```
fn total(prices: [int], discount: int) -> int
  pre discount >= 0 && discount <= 100
  ex total([100, 50], 10) == 135
{
  var sum = 0
  for p in prices { sum += p }
  return sum * (100 - discount) / 100
}
```

An agent tidies this up by moving the discount into the loop. It sends only the two lines:

```
$ oopsie edit shop.oopsie <<'END'
total.6: for p in prices { sum += p * (100 - discount) / 100 }
total.7: return sum
END
saved. compiles, the example holds
total: 544 of 2002 inputs give something else than the base, in 2 ways. Is each of them wanted?
1. 540x total([1, 1], 1)
   base: 1
   now:  0
2. 4x total([-9223372036854775808, -1], 99)
   base: CRASHES at total.6: -9223372036854775808 + -1 does not fit in int
   now:  -92233720368547758
```

The example in the source still passes and the types are fine, but rounding now happens once per item.

## Try it

```
cargo build --release                      # no dependencies
alias oopsie=$PWD/target/release/oopsie
oopsie spec                                # the whole language on one page, meant for a context window
oopsie check examples/calc.oopsie
echo '2 * (3 + 4)' | oopsie run examples/calc.oopsie
oopsie build examples/lru.oopsie -o lru    # native code; needs clang or gcc
```

## What it does

**Edits by address.** `oopsie show` prints the program with the lines of each definition numbered, and `oopsie edit` changes lines by such an address, in any file of the program. Every edit is saved, even one that doesn't compile yet, so no code has to be sent twice. The numbers mean the lines as the agent last saw them. If a line has changed since, the edit is refused and the new text shown. A program with a `main` is compared as a whole, on inputs made from its tests and its own words, so no difference is reported for a state that it can't get into. `oopsie diff` lists all differences to the base, the version before the first edit, and `oopsie accept` moves the base. Lines that no input reached are named.

**Claims.** `oopsie patch` writes an edit only if a claim about it holds. `@same`, `@faster`, `@extend`, `@fix`, `@change`, `@new` and `@delete` each have their own test. `@faster` counts deterministic steps on growing inputs, not noisy time. `@fix` must bring an example that the old version fails. Every claim but `@change` also refuses to drop or loosen a contract, an example or an effect list, so an agent can't get to green by deleting the test. `--forbid-change` closes that exit too: a change must then say for which inputs (`@change price 3f2a9c01de where n > LIMIT`), and nothing may differ for any other, nor in a function that the patch doesn't mention. An edit may change types: old and new values are matched by the names of fields, and what can't be compared is listed, never skipped in silence. If no input ever reaches a line the edit touched, or a condition in it never came out both ways, the claim is refused as untested instead of waved through; in `a && b && c`, each part counts. A bounds check or a `?? default` that nothing ever needed is no reason to refuse, but deleting one is. `oopsie diff HEAD:f.oopsie f.oopsie` gives a reviewer the behavioural differences instead of the textual ones.

**Checking without writing tests.** `oopsie check` runs each function on generated inputs, guided by branch coverage and by the constants in the code. It reports the smallest input that traps or breaks a promise. A file of nine functions takes about 20 ms, and 3 ms if nothing has changed.

**Runs that survive edits.** `oopsie run --session s` records every effect. If the program stops at a bug or an unfinished `?hole`, edit it and run again: recorded commands and file reads are replayed, not repeated, and the run goes on live from there. `--fork N` branches from any point.

**Outside text can't steer.** Text from files, commands and standard input may have been written by someone who wants your agent to misbehave. The compiler follows it, with no annotations, and refuses to let it choose a command, reach a shell, pass for an option or pick which file is written:

```
{"code":"E130","at":"m.oopsie:2","msg":"text from `read_line` at m.oopsie:4 begins an argument of this command,
 where it can pass for an option","hint":"it arrives through show at m.oopsie:4; put `"--"` before it, give it
 a fixed start (`"--name=" + x`), or rule it out: `if starts_with(x, "-") { fail "..." }`. If any text is
 fine here, say so with `trust(x)`"}
```

Ordinary checks are understood, including ones in helper functions, so `if contains(["ls", "wc"], cmd)` is all it takes. An edit that adds `trust(...)` counts as taking back a promise: it needs `@change`, and `--deny trust` forbids it.

**Loops use every core, and nothing else changes.** There is no thread, lock or `async` to get wrong. Native code times a loop as it starts, and splits the rest across cores if enough work is left and its iterations can't affect each other. The result, the failure or the trap is the one the loop would have given in order, down to the message. Sums of floats stay in order, because splitting them changes the last digits. `oopsie build` lists the loops it can split.

**Undo.** A failed `attempt` block takes back everything it did: variables, output and file writes. Effects that can't be undone are a compile error inside one.

**No spooky action.** There is no aliasing, no garbage collector, no borrow checker, no shadowing and no null. A function's signature lists everything it can do to its caller and to the world, so `oopsie ctx f.oopsie name` can print all the context needed for one edit.

**Errors that fix themselves.** Habits from other languages (`let mut`, `Vec<i64>`, `xs.push(1)`, `range(0, n)`, `None`) are recognised and corrected by `oopsie fix`. Guesses, such as a misspelt name, are only ever suggested.

## What is new here, and what isn't

I compared Oopsie with the 75 agent-oriented languages in [this catalogue](https://github.com/aallan/agentlanguages) and searched for more. "Not found" means only that: I may have missed something.

| Idea | Status |
|---|---|
| An edit declares its effect on behaviour and is rejected when tests against the old version contradict it | Not found. Nearest: [Vera](https://github.com/aallan/vera) reports whether an edit keeps its proofs; [SymDiff](https://www.microsoft.com/en-us/research/wp-content/uploads/2016/02//symdiff-symdiff-halmstad-june2015.pdf) compares program versions as a separate research tool |
| `@fix` needs an example the old version fails | Not found as a language rule; good teams do it by hand |
| `@faster` decided by deterministic step counts across input sizes | Not found as an edit rule; step budgets exist elsewhere |
| A claim is refused when the edited lines never ran | Not found |
| Contracts, examples and effects can't be loosened without an explicit `@change` | Not found |
| An edit is refused when it lets outside text reach further than before | Not found. Following untrusted text is well known ([CodeQL](https://codeql.github.com/) for ordinary code, [FIDES](https://commandline.microsoft.com/information-flow-control-moving-toward-secure-autonomous-agents/) and [Flowsh](https://arxiv.org/pdf/2611.41839) for agents), but not as something an edit must answer for |
| A recorded run that continues live after the code is edited, and detects divergence | Deterministic replay is common; I didn't find it combined with holes this way |
| Loops split across cores without annotations | **Not new**; [Futhark](https://futhark-lang.org) and auto-parallelizing C and Fortran compilers do more of it. Here the point is that an agent gets it without a way to introduce a race |
| Contracts, effects, typed holes, counterexamples, JSON errors, content hashes, stale-edit checks, small-context views, rollback | **Not new.** Several languages have each of these |

## Speed

Seconds for the whole process, best of 3 (Python: one run); lower is better. Oopsie checks every index and every integer operation. Reproduce with `bench/run.py`, which also checks that all versions print the same.

| kernel | Oopsie, 4 cores | Oopsie, 1 core | C (clang -O2) | Rust -O | Go | Node | CPython |
|---|---|---|---|---|---|---|---|
| n-body, 10M steps | 0.67 | 0.66 | 0.65 | **0.48** | 0.86 | 1.16 | ~52 (scaled) |
| matrix product, 1000² | **0.12** | 0.37 | 0.33 | 0.36 | 0.55 | 1.36 | 41.8 |
| prime sieve, 5 × 20M | **0.75** | 1.34 | 1.29 | 1.24 | 1.21 | 1.47 | 13.5 |
| hash map, 5M updates | **0.30** | 0.31 | - | 0.41 | 0.48 | 1.19 | 3.2 |
| word count, 2M words | 0.26 | 0.26 | - | **0.17** | 0.40 | 0.81 | 1.2 |
| binary trees, depth 20 | **1.01** | 2.68 | 4.46 | 5.50 | 4.49 | 4.63 | 29.5 |
| recursive fib(40) | 0.48 | 0.48 | **0.29** | 0.31 | 0.59 | 1.18 | 14.0 |

Read these with care:

- The first column uses four cores and the others one, though Go's collector runs beside the program. The source has nothing in it about threads. A C or Rust programmer could split the same three loops by hand; compare the one-core column for the quality of the code itself.
- Four of the seven kernels have no loop that can be split, and gain nothing.
- On one core, two wins come from library choices. Trees use per-size free lists, where the C and Rust versions call the system allocator; a C program with an arena would win. Rust's default hash function is slower because it resists hostile keys.
- `fib` pays for overflow checks and `pre` on every call. `words` copies substrings where Rust borrows them.
- `oopsie run` without `--native` is a tree-walking interpreter, about 4 times slower than CPython on `fib`. It exists for checking and sessions. Compiling a small program takes about 0.4 s.
- One machine (4 cores, Xeon 2.6 GHz), and small kernels rather than applications.

## How far can a claim be trusted?

Claims are tested, not proved, so I measured how often a false one gets through. The script below plants one small bug at a time (`<` for `<=`, `+` for `-`, and so on) in the three examples and the JSON library, and claims `@same`. It prints the same numbers on every run.

| What | Command | Result |
|---|---|---|
| Planted bugs that are refused | `python3 tests/mutants.py` | **285 of 290** |
| Harmless rewrites that are accepted | `python3 tests/mutants.py --honest` | **82 of 85** |
| Right edits with a true claim that were refused, among 27 patches by agents | `python3 benchmarks/agent_ab/ab.py replay` | **0** (was 5) |

- All 5 that got through are real misses, and all are in the JSON library: they shift its limit on nesting, and no input nests that deep. `--show` lists them. The other files have no misses, but they are short.
- 8 of the 285 were refused because no input tested the edit, not because a counterexample was found.
- The 3 harmless rewrites were sent back for the same reason: no input told old and new apart. None was called wrong.
- Ten times the `--effort` finds 4 more bugs by example, but lets 6 through: at the edge of a UTF-8 range, code that was untested before now counts as tested.
- The inputs are random but always the same. With five other seeds, 5 or 6 bugs got through, and 0 to 6 of the 85 harmless rewrites were sent back.
- An earlier version of this page said 312 of 319 and 90 of 90. The JSON library was rewritten since then and has fewer places for bugs, so the numbers can't be compared.

These are one-character bugs in small programs. The rate for the mistakes an agent really makes may differ. Expect worse on functions that need long structured text and have no `ex` to start from. [benchmarks/AUDIT.md](benchmarks/AUDIT.md) explains why earlier versions of this page gave other numbers, and lists what an adversarial audit of the checks found.

## Is it easier for agents?

**Not shown so far, and it costs more.** The same small model solved four tasks in Oopsie and in Python, five times each, with the same prompts and budget and hidden tests that neither saw. Python agents had `pytest` and `mypy`; Oopsie agents had `oopsie spec` and the CLI.

| | Oopsie | Python |
|---|---|---|
| First version passes all hidden tests | 17 of 20 | 20 of 20 |
| Final version passes all hidden tests | 20 of 20 | 20 of 20 |
| Silent bug: the agent says DONE, hidden tests fail | 0 of 20 | 0 of 20 |
| False rejection: checks that failed on a right program | 5 of 30 | 15 of 69 |
| Turns, when solved: median (range) | 9 (5 to 20) | 4 (2 to 8) |
| Tokens read and written, when solved¹ | 185,537 (56,233 to 755,599) | 50,104 (18,149 to 86,555) |
| Seconds, when solved | 126 (31 to 695) | 50 (18 to 120) |
| Cost per run, all runs | $0.018 | $0.007 |

¹ 19 of the 20 Oopsie runs: `notes-ratchet-5` has no token count. Whatever it was, the median lies between 184,593 and 190,770. One of the 10 extra runs below lacks it too.

- Both got everything right in the end, so this says nothing about which language prevents more bugs. The tasks were too easy for that.
- Oopsie took 3.7 times the tokens and 2.5 times the time. Every agent has to learn it from the spec first.
- No agent used `oopsie patch` unless told to. In 10 extra runs that had to, the gate refused 5 right edits with true claims out of 27 patches, always over a guard that is never needed. The agents got through by deleting it. The gate now accepts those 5 and refuses the deletions.

A pilot with six harder tasks, 12 runs per arm, went against Oopsie: 4 of 12 runs ended with a silent bug, against 1 of 12 in Python. The four have one cause: `len` and `slice` counted bytes, and the tasks meant characters. The claim gate stopped no bug there; agents claimed `@change`, which promises nothing, 73 times, and never `@same`. See [the pilot](benchmarks/agent_ab/v2/PILOT.md).

Since then text counts characters, the gate compares across changed types, `@change` can be forbidden, and three tasks that nobody failed were replaced by harder ones ([rubric](benchmarks/agent_ab/V2.md), [audit](benchmarks/AUDIT.md)). A [second pilot](benchmarks/agent_ab/v2/PILOT2.md) with 36 more runs shows **no advantage of Oopsie over Python agents that are told to compare with the old version**:

| 12 runs each | Python | Python that compares | Oopsie through `patch` |
|---|---|---|---|
| Right | 9 | 11 | 9 |
| Silent bug in what was there before | 3 | 0 | 0 |
| Silent bug in what is new | 0 | 1 | 2 |
| Cost of a right program | $0.031 | $0.030 | $0.155 |

The gate refused 61 of 85 patches. 27 of the 37 refusals for a claim or a crash were not needed, and none stopped a bug. 12 runs per arm are too few to tell 1 bug from 2.

`oopsie edit` was built after that, against what cost the agents most: refusals, code sent again and long answers. In a [third pilot](benchmarks/agent_ab/v2/PILOT3.md) with 24 runs on the same six tasks, **the gap in cost shrank from 5.2 to 1.6 times, and is not closed**:

| 12 runs each | Python that compares | Oopsie with `edit` |
|---|---|---|
| Right | 11 | 12 |
| Silent bug | 1 | 0 |
| Cost of a right program | $0.036 | $0.058 |
| Seconds | 446 | 226 |

12 against 11 can be chance, and `edit` had been tried out on these six tasks while it was built. So this doesn't show that Oopsie is safer.

Before that, the 85 patches of the second pilot were sent through it without a model ([`edits.py`](benchmarks/agent_ab/v2/edits.py)): it saves all 83 that contain code (10 of them don't compile yet), where the gate had applied 24, and answers with 56 KB instead of 232 KB in total. Of 57 bugs planted in the right solutions that the hidden tests catch, 53 appear as a difference if nothing should have changed. If a feature was added at the same time, the answer differs from that for the right solution in 48 of 57 ([`shown.py`](benchmarks/agent_ab/v2/shown.py)). Somebody still has to notice it.

The rules, raw transcripts and limits are in [`benchmarks/agent_ab`](benchmarks/agent_ab/README.md). To grade the saved programs again: `python3 benchmarks/agent_ab/ab.py report`.

`examples/calc.oopsie` and `examples/lru.oopsie` are unedited programs from an earlier trial without a control group.

## Limits

- `oopsie edit` stops nothing. It shows differences, and an agent can ignore them. Like the claims, it has only seen the inputs that it tried, and it groups them by a rule of thumb: two differences that look alike but for numbers and names count as one kind.
- Claims are **tested, not proved**. A difference that needs a rare input can get through, as the table above shows. An edit is refused if its own conditions never came out both ways, but for a condition elsewhere in the function that is only noted (`one_sided`).
- A guard that was never needed is **not proven** to be needless. The compiler proves that only in simple cases, such as `i < len(xs)` inside `for i in 0..len(xs)`. What counts as a guard is a rule about its form: it compares a position or size, or gives a plain default, and keeps an operation that can trap from running.
- The gate compares a patch with the program in the file. It can't know about a guard that an agent wrote and dropped before it submitted anything.
- The check on outside text knows a fixed list of programs that run their arguments as code (54 names: shells, `python3`, `env`, `sed` and so on). It can't know what every program does with an argument. A fixed start is taken as your decision, so `"--to-command=" + x` for `tar` is allowed.
- The check on outside text follows data, not decisions: `if line == "x" { cmd = "rm" }` is allowed, because your program wrote `rm`. It doesn't watch which files are *read*, what is printed, or what a command does with its standard input unless that command is an interpreter. `args()` is trusted.
- The gate protects what exists. **For new behaviour there is nothing to compare with**, so it needs tests. Of the bugs planted in honest patches for six tasks, 31 of 406 got through if they changed what was there before, and 48 of 109 if they showed only in what was new ([audit](benchmarks/AUDIT.md#what-the-new-tasks-found)).
- `where COND` is only as strict as the condition. One that is always true is refused, one that is nearly always true is accepted, with the numbers in the answer. All of those 31 lay where the claim allowed a difference.
- `@same` can't judge real effects. Files, commands, time and randomness are simulated during checks.
- Loops are split only when they are simple enough: no effects, no `return`, and only totals or `xs[i]` changed. Maps filled in a loop, float sums and `while` loops run on one core. A split loop needs more memory. Recursion that uses over 256 MB of stack inside a loop that updates `xs[i]` in place can stop with a `depth` trap that one core would have avoided.
- No generics, closures, nested patterns, explicit threads, sockets or package manager. The standard library is one JSON module, itself written in Oopsie.
- Native code has no locals in its trap reports, doesn't check `post` or `cost`, and doesn't work with `--session`.
- Tested on Linux x86-64 only.

## Next

In rough order of value to agents:

1. **Proof where it's cheap.** Hand claims to an SMT solver and label each result proved or tested.
2. **More loops on more cores**: counting into maps, and searches that `return` early.
3. Generics, nested patterns, an MCP server and a WebAssembly target.

## Layout

`src/` holds the toolchain: `edit` (edits by address, and the report), `parser`, `check` (types and effects), `interp` (reference semantics), `verify` (input generation and comparison), `adapt` (old and new values across a changed type), `claims`, `guard` (which edits were tested, and which guards are gone), `prove` (code that can never run), `flow` (where outside text goes), `par` (loops that can be split), `cgen` (C output). `runtime/oopsie.h` is the native runtime and `std/` the library.

`cargo test` runs the end-to-end tests, including the patches that agents submitted in the benchmark, and checks on random programs that nothing `prove` calls dead ever runs. `tests/fuzz.py` writes random programs and compares the interpreter, native code and native code under sanitizers. `tests/flow.py` does the same for the check on outside text: it writes programs that move marked text around, and looks for the mark in commands and paths. `tests/par.py` splits every loop it can, ready or not, and checks the outcome against the interpreter, with sanitizers for races and memory errors. `tests/text.py` compares the text functions with Python. `tests/mutants.py` measures how many false claims get through.
