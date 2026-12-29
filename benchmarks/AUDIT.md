# Audit of the claim gate

> The language is now called **Oopsie**. This record keeps the name it had at the time, Ratchet, with the command `ratchet` and files that end in `.rat`.

## Which planted-bug number is right?

All of them were measured, but on different files and different versions of the gate. Only the last line is current.

| Number | What it covered | State of the gate |
|---|---|---|
| 110 of 146 | the JSON library alone | before edits to lines that never ran were refused, and with weaker generated text |
| 245 of 251 | the JSON library, three examples and one scratch file that was never committed | just after that rule was added. 18 of the 245 were refused as untested, not by a counterexample |
| 230 of 240 | the JSON library and the examples in this repository | after an example with a surrogate pair was added to the library. Inputs then reached those lines, so bugs there were no longer refused as untested, and some got through |
| 307 of 319 | the same files | after the audit below. The library has more code since it became strict, so there are more places for bugs |
| 312 of 319 | the same files | conditions are followed part by part, see below. 9 of the 312 were refused as untested |
| **285 of 290** | the same files | current. The library was rewritten when text began to count characters and has fewer places for bugs, so this is not comparable with the line above. 8 of the 285 were refused as untested |

The drop from 245 of 251 to 230 of 240 was not only the missing scratch file: the misses went from 6 to 10 because "untested" is a blanket refusal and "tested" is not. Refusing everything untested makes the number look better than the search is.

One command per metric, and the output does not vary between runs. It does vary with the seed of the generator, which is fixed in `src/verify.rs`: with seeds 1 to 5, 5 or 6 bugs get through and 0 to 6 of the 85 harmless rewrites are sent back.

```
python3 tests/mutants.py            # planted bugs refused
python3 tests/mutants.py --honest   # harmless rewrites accepted
python3 benchmarks/agent_ab/ab.py replay    # the agents' recorded patches, before and after
python3 benchmarks/agent_ab/v2/replay.py    # the same for the patches of the first pilot
python3 benchmarks/agent_ab/v2/honest.py --planted    # reference solutions as patches, and bugs planted in them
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

## What the first pilot of the second benchmark found

36 agents, see [PILOT.md](agent_ab/v2/PILOT.md). "Before" is commit `1f33a4e`.

| Problem | Before | Now | Test |
|---|---|---|---|
| **Text counted bytes.** `len("zoé")` was 4, and nothing warned. All four silent bugs of the Ratchet agents were this one | 4 of 12 runs wrong | `len`, `slice`, `index_of`, `split(s, "")` and `code` count characters. Bytes are only counted by name: `byte_len`, `byte_slice`, `byte_at`. `E131` refuses a position of one kind where the other belongs. The four programs, with nothing but the names translated, pass every hidden test | `text_is_measured_in_characters`, `positions_in_bytes_and_in_characters_do_not_mix`, `tests/text.py` |
| **No comparison after a type changed**, and mostly no word about it | 30 of 69 changed functions, 25 of them in silence | values are matched by the names of fields and parameters. Of the 30, 22 are compared today and 8 are named as not comparable, in whole or in part (`replay.py --blind`) | `a_new_field_does_not_end_the_comparison`, `what_cannot_be_compared_is_said_loudly` |
| **`parse_int(x) ?? 0` after a check of the digits** counted as an untested line | true `@extend` refused | the compiler proves that the default is never used | `a_default_that_cannot_be_reached_needs_no_test` |
| **`@change` promises nothing**, and agents claimed little else | 73 accepted, against 2 `@extend` | `--forbid-change` refuses it without a limit, `where COND`, if old and new can be compared. Nothing may differ outside of the limit, and a condition that is always true is refused. Of the 46 patches accepted then, 8 would go in unchanged | `a_change_can_be_limited_to_some_inputs`, `changes_can_be_forbidden` |
| **`push` inside `attempt`** copied the whole list each time | 40,000 pushes: 2.3 s | 0.001 s | `growing_in_attempts_copies_nothing` |

What a function that can't be compared does is judged by the functions that use it: if they can be compared and do nothing new, the edit is accepted, and `judged_by` names them. If nothing can vouch for it, it says "nothing" and asks for a test (`what_cannot_be_compared_is_judged_by_what_uses_it`).

## What the new tasks found

The reference solutions of the six tasks were sent to the gate as patches with true claims, and bugs were planted in them. That showed more than the agents did:

| Problem | Before | Now | Test |
|---|---|---|---|
| Changing a map inside `attempt` copied it | the reference of `stock` took 8.6 s | 0.2 s; only what changed is written down | `changing_maps_in_attempts_copies_nothing` |
| The interpreter lost `x` in `f(mut x, g()?)` if `g` failed. My own change to `push` had uncovered this | `check` and `patch` crashed | fixed; `tests/fuzz.py --undo` now makes such lines | `an_argument_that_fails_loses_no_variable` |
| `main` was tried on lines without a common thread, so a program never got into an interesting state | a wrong `@same main` for `desk` was accepted | the search keeps input that gets further, begins with the inputs in `tests/`, and looks for what sets the versions apart | `states_that_the_program_builds_are_tried`, `inputs_of_the_tests_show_what_a_program_reads` |
| An input on which the old version runs out of steps counted as compared. The old `desk` counts seconds, so that was up to 1,621 of 2,103 inputs for one function | silence; four planted bugs that need a night or a weekend went through | counted apart (`unfinished`); what ran only there is untested; the most promising ones get a second try with 30 times the steps. All four are refused | `an_input_that_the_old_version_does_not_finish_is_no_evidence` |
| An unmentioned function that was compared only in part was not listed | silence | listed | `what_depends_on_something_that_is_gone_is_not_called_a_difference` |
| A new parameter got an empty value, with which the new version ran for ever | more than 400 s for one patch | 9 s; it gets values from real runs, and long runs have a quota | `a_new_parameter_gets_a_value_that_makes_sense` |
| A field that is gone was filled in with something made up | counterexamples that mean nothing | such cases are `undecided` and counted | `what_depends_on_something_that_is_gone_is_not_called_a_difference` |
| `@extend` allowed a `fail` to become a trap | accepted | refused | `an_extension_may_not_trap_where_the_old_version_failed` |
| Shrinking a counterexample could go on for ever | `check` hung with one seed | ends within its budget | `shrinking_ends` |
| A new version that overflows only on numbers like 9223372036854775807 | refused or accepted by luck | accepted with a note, `huge`, if the program never has such numbers | `numbers_that_a_program_never_has_are_only_mentioned` |

Then one bug at a time was planted in these honest patches. A bug counts as one in what stays if it shows on a random input for which nothing may change:

| Patch with `--forbid-change` | Refused by the gate | Noticed by the tests that agents see |
|---|---|---|
| Reference solutions | 0 of 6 | 0 of 6 |
| **Bugs in what stays** | **375 of 406** | 368 of 406 |
| - of these, missed by the tests that agents see | 34 of 38 | - |
| **Bugs that show only in what is new** | **61 of 109** | 10 of 109 |
| - of these, missed by the tests that agents see | 51 of 99 | - |
| Edits that turned out to be harmless | 8 of 33 | 0 of 33 |

- **The gate guards what stays.** It and the tests miss different bugs there: only 4 of 406 get past both.
- **A claim is as strong as its condition.** The 31 that got through are all where the claim allows a difference. In `leases` that is `where len(q.leases) > 0`, in `orders` any input with an order in it, and in `intake` a date that was refused before, which `@extend` leaves open. With `where contains(text, ".")` in place of that `@extend`, none of the 86 bugs in `intake` gets through.
- **For what is new, there is nothing to compare with.** The 48 that got through are all silent. New commands need tests, in Ratchet as in Python.

## Two gate problems that the agent benchmark found

Both are fixed. "Before" is commit `2ee90a5`, and "after" the commit that fixed them, `69bdb9a`.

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
- Today, with the programs brought up to date (`byte` is now `code`), 26 of the 1,225 are accepted. 25 look equivalent. One overflows, but only on numbers that the program never has, and the answer says so. 4 of the 513 harmless rewrites are refused.
- **The price:** 17 of those 40 are now refused as untested. Each changes `<` to `<=` or 0 to 1 in a comparison, and no input made the two forms decide differently. The gate can't tell that from a bug it failed to find, so the author has to answer with an `ex`, or `--untested`.
- With other seeds the new gate sends back slightly more harmless rewrites than the old one: 4.8 of 90 on average over seeds 1 to 5, against 3.6.
- The old gate refused the deletions too, but with the words it used for adding a guard, and `--untested` was the way out.
- The proof covers little: comparisons of whole numbers and lengths, and keys known to be in a map. None of the agents' guards is among them, so their notes say "never", not "can't". A test runs 1,500 random programs and checks that nothing proven dead ever happens; 25,000 more were run once.

While measuring this, `tests/mutants.py` turned out to plant bugs in comments, and to mix up functions written on one line. The numbers above, before and after, are from the corrected script; 307 and 90 did not change.

## What the second pilot found

36 agents, see [PILOT2.md](agent_ab/v2/PILOT2.md). Nothing here is fixed yet.

| Problem | Seen in |
|---|---|
| **A wide `where` lets a bug through.** `parse` was limited to lines of four words. That covers `done`, `fail` and `beat` too, where a planted bug breaks 129 of 300 old inputs. The answer shows the difference only as information | 24 of 86 conditions are wider than needed; one of 4 patches with a planted bug got through |
| New code is refused for a crash in a state that the program never has | 11 of 37 refusals |
| After a type changed, the gate asks for tests of lines that only the old version has, or accepts no form of the claim. Agents then write the function again under a new name, and only its callers are compared | 7 |
| `where` or `@same` for a struct is refused, though a struct promises nothing in any case | 5 |
| It counts as a difference if the old version crashes and the new one fails cleanly | 2 |
| The usage text offers `--allow-change` where it is forbidden | 7 errors in the text |
| `attempt` copied a map in full if any function in it could replace that map, even if none did (fixed since: the replaced map is set aside instead) | 40,000 commands: 5.9 s instead of 0.005 s |

## Parallel loops

Loops are split between threads of one process. There is no `fork()` in them, so output that is still buffered can't be duplicated. `failing_split_loops_leave_nothing_behind` makes 12 split loops fail and one trap, 20 times over, and checks that every line appears once, that undone output stays undone, and that open files and threads are the same in number afterwards. It passed on the old code too, so there was no bug here. It does catch a descriptor leak planted in the failure path.

The only `fork()` is in `run_cmd`. It flushes output first, the child does nothing but start the command, and the command inherits no other open files. Reading it turned up one leak: if the system ran out of descriptors while its pipes were being made, the first ones stayed open. No program could go on after that failure, so it did no harm, but it is fixed. No test covers it.

## What is still open

- Five planted bugs still get through (see the README).
- What counts as a guard is a rule about its form. A wrong comparison that looks like a bounds check, never fires and is new in the edit is accepted with a note.
- An agent can still leave a guard out of its first patch. The gate compares with the program in the file and never sees what was dropped before.
- The gate was changed until it accepted the reference patches of the six tasks, so they are no blind test of it. The second pilot is one, and it went badly, see [above](#what-the-second-pilot-found).
- `--forbid-change` is as strict as the condition. One that covers nearly every input proves little: in `orders` nearly every input of `main` has an order in it. The answer then says how many cases lie inside, and which lines ran only there.
- A case that reads a field which is gone counts as undecided, even if its value would not matter. Functions with many such cases are judged by their callers.
- Where the old version needs more than 12 million steps, nothing is compared. The answer says for how many inputs (`unfinished`), and `--effort 10` allows ten times as many steps.
- An overflow or an endless loop that needs numbers far beyond those of the program is only noted. "Far beyond" means 16 times the largest number in the code or in real runs, and at least a million.
- A list whose elements are changed (not appended) before a possible failure in the same `attempt` is copied once for each attempt.
- Taking the first entry of a large map again and again is quadratic, as in Python's `dict`: 16.5 s for 225,000 entries.
- Two of the 50 benchmark runs, `notes-ratchet-5` and `busiest-ratchet-patch-1`, have no token count. They are left out of the token medians and marked in the tables.
- The list of programs that run their arguments as code is a list. A program that is not on it is not recognised.
- `--` is taken to end the options even where it is itself the value of an option, as in `["grep", "-e", "--", x]`. The checker can't know which options take a value.
- An error message about a file name that is not UTF-8 differs between the interpreter and native code.
