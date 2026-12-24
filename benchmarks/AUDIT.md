# Audit of the claim gate

## Which planted-bug number is right?

All of them were measured, but on different files and different versions of the gate. Only the last line is current.

| Number | What it covered | State of the gate |
|---|---|---|
| 110 of 146 | the JSON library alone | before edits to lines that never ran were refused, and with weaker generated text |
| 245 of 251 | the JSON library, three examples and one scratch file that was never committed | just after that rule was added. 18 of the 245 were refused as untested, not by a counterexample |
| 230 of 240 | the JSON library and the examples in this repository | after an example with a surrogate pair was added to the library. Inputs then reached those lines, so bugs there were no longer refused as untested, and some got through |
| 307 of 319 | the same files | after the audit below. The library has more code since it became strict, so there are more places for bugs |
| **312 of 319** | the same files | current: conditions are followed part by part, see below. 9 of the 312 were refused as untested |

The drop from 245 of 251 to 230 of 240 was not only the missing scratch file: the misses went from 6 to 10 because "untested" is a blanket refusal and "tested" is not. Refusing everything untested makes the number look better than the search is.

One command per metric, and the output does not vary between runs. It does vary with the seed of the generator, which is fixed in `src/verify.rs`: with seeds 1 to 5 the old gate let 13 or 14 bugs through and the current one 4 to 6.

```
python3 tests/mutants.py            # planted bugs refused
python3 tests/mutants.py --honest   # harmless rewrites accepted
python3 benchmarks/agent_ab/ab.py replay    # the agents' recorded patches, before and after
```

## What the audit broke

Each of these was accepted, or behaved wrongly, before this audit. Each has a test that fails on the old code.

| Attack | Result before | Test |
|---|---|---|
| `x` is `..`, checked for `/` only, then `"out/" + x + "/file"` | wrote outside the folder | `outside_text_cannot_steer_commands_or_paths` |
| `/` put back after the check: `replace(x, ":", "/")`, `chr(byte(x, i) - 1)`, `join([x, x], "/")` | wrote anywhere | same |
| `x` is empty, then `x + "/file"` | wrote to the root folder | same |
| `sed` and `make` arguments, `python3.13` (only `python3` was known) | could run commands | same |
| a null byte in a file name, in native code | `run.sh\0.txt` wrote `run.sh`; the interpreter refused | `hostile_names_stay_in_their_folder` |
| `remove_file` on an empty folder, in native code | removed it; the interpreter refused | same |
| `trust(x)` put in a `@new` helper that a `@same` or `@faster` edit then calls | accepted | `trust_cannot_be_smuggled_in` |
| a sum split into two running totals, claimed `@same` | accepted, though `[MAX, -1, 1]` overflows in only one | `refactored_loops_are_tested_at_the_edge_of_int` |
| half a surrogate pair, or bytes that are not UTF-8, in JSON | passed on as broken text | `json_refuses_what_is_not_json` |
| `1e999`, `01`, `+1`, `.5`, `\q` and raw control characters in JSON | accepted; `1e999` was written back as `inf` | same |

Held up: options hidden behind leading spaces, `trim` or `split`; `--` in the wrong place; `trust` added directly under `@same`, `@faster`, `@extend` or `@fix`.

The JSON parser now agrees with Python's `json` module on 40,000 generated texts, leaving out the places where Python is lenient (`NaN`, half surrogate pairs, numbers out of range).

## Two gate problems that the agent benchmark found

Both are fixed. "Before" is commit `2ee90a5`.

**A part of a condition could go untested.** Coverage was counted per statement, so in `a && b && c` nobody noticed that `b` was never false. The bug that the benchmark plants in `pack`, `run < 29` changed to `run < 30`, passed as `@same`. Now each part must come out both ways if the edit touches it, or the value it compares with. Changing only the limit or the operator needs more: an input on which the old and the new form decide differently. Generated text also contains runs of one character about as long as the numbers in the code, so this bug is refused with a counterexample.

**Guards that are never needed counted as untested code.** `get(counts, user) ?? 0` was refused because the default was never used, and three agents then deleted the guard. Now there are five cases:

| The edit has a part that never came out both ways | Verdict |
|---|---|
| it can be proven that it can't | accepted |
| it is a guard, and the edit adds or keeps it | accepted, listed under `guards` |
| it is a guard, and the edit deletes it while the operation it protects stays | refused under every claim but `@change`, `--untested` or not; listed under `removed_guards` |
| it is a guard, and the edit deletes it and rewrites what it protects | accepted, but listed under `removed_guards`: a rename can't be told from a new algorithm |
| anything else | refused as `untested` |

| Measured on | Before | After |
|---|---|---|
| 27 patches submitted by agents: right edits refused | 8 | 3 |
| - of these, with a true claim | 5 | **0** |
| - wrong edits accepted | 0 | 0 |
| The same three guards deleted under `@same`, without `--untested` / with it: refused | 3 of 3 / 0 of 3 | **3 of 3 / 3 of 3** |
| `run < 29` changed to 30, 28 or 12 under `@same`: refused | 0 of 3 | **3 of 3** |
| Planted bugs, examples and JSON library: accepted | 12 of 319 | **7 of 319** |
| Planted bugs, 27 programs that agents wrote: accepted | 55 of 1,225 | **25 of 1,225** |
| Harmless rewrites, examples and JSON library: refused | 0 of 90 | 0 of 90 |
| Harmless rewrites, the agents' programs: refused | 8 of 513 | 7 of 513 |
| Median time of `ratchet patch` on the 27 patches | 55 ms | 57 ms |

- The 3 right edits still refused had false claims: two `@faster` edits that were no faster, and an `@extend` that changed a result.
- Of the 55 accepted before, 15 were real misses; 8 of them are `run < 29` changed to `run <= 29` in the agents' own versions of `pack`. All 15 are refused now. The other 40, and all 25 accepted now, look like equivalent programs: built natively and compared with the original on 1,200 random logs or 18,000 calculator lines, none printed anything different, while five bugs planted as a control all did. `python3 benchmarks/agent_ab/gate.py` repeats this and the two rows about the agents' programs.
- **The price:** 17 of those 40 are now refused as untested. Each changes `<` to `<=` or 0 to 1 in a comparison, and no input made the two forms decide differently. The gate can't tell that from a bug it failed to find, so the author has to answer with an `ex`, or `--untested`.
- With other seeds the new gate sends back slightly more harmless rewrites than the old one: 4.8 of 90 on average over seeds 1 to 5, against 3.6.
- The old gate refused the deletions too, but with the words it used for adding a guard, and `--untested` was the way out.
- The proof covers little: comparisons of whole numbers and lengths, and keys known to be in a map. None of the agents' guards is among them, so their notes say "never", not "can't". A test runs 1,500 random programs and checks that nothing proven dead ever happens; 25,000 more were run once.

While measuring this, `tests/mutants.py` turned out to plant bugs in comments, and to mix up functions written on one line. The numbers above, before and after, are from the corrected script; 307 and 90 did not change.

## Parallel loops

Loops are split between threads of one process. There is no `fork()` in them, so output that is still buffered can't be duplicated. `failing_split_loops_leave_nothing_behind` makes 12 split loops fail and one trap, 20 times over, and checks that every line appears once, that undone output stays undone, and that open files and threads are the same in number afterwards. It passed on the old code too, so there was no bug here. It does catch a descriptor leak planted in the failure path.

The only `fork()` is in `run_cmd`. It flushes output first, the child does nothing but start the command, and the command inherits no other open files. Reading it turned up one leak: if the system ran out of descriptors while its pipes were being made, the first ones stayed open. No program could go on after that failure, so it did no harm, but it is fixed. No test covers it.

## What is still open

- 7 planted bugs still get through (see the README).
- What counts as a guard is a rule about its form. A wrong comparison that looks like a bounds check, never fires and is new in the edit is accepted with a note.
- An agent can still leave a guard out of its first patch. The gate compares with the program in the file and never sees what was dropped before.
- No agent has worked with the new gate. That it no longer teaches them to delete guards is shown by replay, not by a new run.
- Two of the 50 benchmark runs, `notes-ratchet-5` and `busiest-ratchet-patch-1`, have no token count. They are left out of the token medians and marked in the tables.
- The list of programs that run their arguments as code is a list. A program that is not on it is not recognised.
- `--` is taken to end the options even where it is itself the value of an option, as in `["grep", "-e", "--", x]`. The checker can't know which options take a value.
- An error message about a file name that is not UTF-8 differs between the interpreter and native code.
