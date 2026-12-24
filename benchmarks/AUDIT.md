# Audit of the claim gate

## Which planted-bug number is right?

All of them were measured, but on different files and different versions of the gate. Only the last line is current.

| Number | What it covered | State of the gate |
|---|---|---|
| 110 of 146 | the JSON library alone | before edits to lines that never ran were refused, and with weaker generated text |
| 245 of 251 | the JSON library, three examples and one scratch file that was never committed | just after that rule was added. 18 of the 245 were refused as untested, not by a counterexample |
| 230 of 240 | the JSON library and the examples in this repository | after an example with a surrogate pair was added to the library. Inputs then reached those lines, so bugs there were no longer refused as untested, and some got through |
| **307 of 319** | the same files | current. The library has more code since it became strict, so there are more places for bugs |

The drop from 245 of 251 to 230 of 240 was not only the missing scratch file: the misses went from 6 to 10 because "untested" is a blanket refusal and "tested" is not. Refusing everything untested makes the number look better than the search is.

One command per metric, and the output does not vary between runs:

```
python3 tests/mutants.py            # planted bugs refused
python3 tests/mutants.py --honest   # harmless rewrites accepted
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

## Parallel loops

Loops are split between threads of one process. There is no `fork()` in them, so output that is still buffered can't be duplicated. `failing_split_loops_leave_nothing_behind` makes 12 split loops fail and one trap, 20 times over, and checks that every line appears once, that undone output stays undone, and that open files and threads are the same in number afterwards. It passed on the old code too, so there was no bug here. It does catch a descriptor leak planted in the failure path.

The only `fork()` is in `run_cmd`. It flushes output first, the child does nothing but start the command, and the command inherits no other open files. Reading it turned up one leak: if the system ran out of descriptors while its pipes were being made, the first ones stayed open. No program could go on after that failure, so it did no harm, but it is fixed. No test covers it.

## What is still open

- 11 planted bugs still get through (see the README).
- **Found by the agent benchmark:** in `a && b && c` the gate doesn't notice that `b` was never false. Changing `run < 29` to `run < 30` in the benchmark's `pack` passes as `@same` for that reason.
- **Also from there:** the rule for untested lines refuses right edits that contain a guard which is never needed, like the fallback in `get(m, k) ?? 0`: 5 of 27 patches. The agents answered by deleting the guard.
- The list of programs that run their arguments as code is a list. A program that is not on it is not recognised.
- `--` is taken to end the options even where it is itself the value of an option, as in `["grep", "-e", "--", x]`. The checker can't know which options take a value.
- An error message about a file name that is not UTF-8 differs between the interpreter and native code.
