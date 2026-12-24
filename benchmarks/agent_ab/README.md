# Ratchet against Python, written by the same small model

```sh
cargo build --release
python3 benchmarks/agent_ab/ab.py selftest                         # half a minute, no model
python3 benchmarks/agent_ab/ab.py run --reps 5 --jobs 3            # 40 agents
python3 benchmarks/agent_ab/ab.py run --reps 5 --jobs 3 --tasks busiest,pack --langs ratchet-patch     # 10 more, see below
python3 benchmarks/agent_ab/ab.py report                           # two minutes, no model: grade the saved programs, print the tables
```

`run` skips what is already in `results/`; give it `--out` for a fresh batch. It needs the `claude` command, signed in. `selftest` and `report` don't use a model. All of it needs Linux with user namespaces or root, `pytest` and `mypy`.

## Setup

| | Ratchet | Python |
|---|---|---|
| Told about the language | "Begin with `ratchet spec`" | nothing: the model knows Python |
| Tools | the `ratchet` command | Python 3.13, `pytest`, `mypy` |
| Program runs as | `ratchet run --native main.rat` | `python3 main.py` |

Everything else is the same: the model (`--model`, by default `claude-haiku-5-5`), the system prompt, the task text word for word (`prompt.md`, `tasks/*/task.md`), one shell tool, 40 turns, $0.25 and 20 minutes at most.

| Task | Kind | Start |
|---|---|---|
| `calc` | write a calculator with variables, 64-bit limits and exact errors | nothing |
| `busiest` | make a slow function fast, output unchanged on every input | working program, quadratic |
| `pack` | fix a planted bug (a magic number), stored data must stay readable | program with the bug |
| `notes` | use names and words from strangers in file paths and a `grep` command | nothing |

**Isolation.** Every command of an agent runs in `jail.sh`: its own folder, its own `/tmp`, no network, no home folders, so neither this repository nor another run is visible. The Ratchet agent has no Python and the Python agent has no Ratchet.

**Hidden tests.** `holdout.py` runs both languages through standard input and output. Expected results are written by hand, built together with the input, or taken from the slow original, never from a reference solution. `selftest` shows that a reference program in each language passes all of them and that the slow and the buggy original fail.

## What is counted

These rules were fixed and committed before the first counted run.

- **First version**: the first program that the agent checked or ran, saved at that moment. It "never crashes" if it compiles and ends with exit code 0 in every hidden test.
- **Silent bug**: the agent says DONE, and a hidden test fails. The line below it counts those where `ratchet check`, or `pytest`, passes on the final program.
- **False rejection, `patch`**: the gate refused an edit. The edit is then applied as `@change`, which makes no promise about behavior. If that program passes every hidden test, the edit was right. The line below it, added after the runs, leaves out those whose claim was false.
- **False rejection, checks**: `ratchet check`, or `pytest` or `mypy`, failed on a program that passes every hidden test. For Python that is mostly a wrong test that the agent wrote itself.
- **Tokens** include everything the model reads again on each turn, most of it from cache. Medians are over the runs that were solved.

Every run leaves a folder in `results/`: the transcript, each shell command with exit code and time (`commands.jsonl`), each call of a tool (`tools.jsonl`), every version of the program, every patch with the gate's answer, and `run.json` with turns, tokens, seconds and cost.

## Results

40 runs, 5 per task and language, for $0.51 in all. Tables for each task: `results/tables.md`.

| | Ratchet | Python |
|---|---|---|
| First version compiles and never crashes | 17 of 20 | 20 of 20 |
| First version passes all hidden tests | 17 of 20 | 20 of 20 |
| Final version passes all hidden tests | 20 of 20 | 20 of 20 |
| Silent bug: the agent says DONE, hidden tests fail | 0 of 20 | 0 of 20 |
| - and `check` or `pytest` passes on that program | 0 of 20 | 0 of 20 |
| False rejection: right edits refused by `patch` | 0 of 0 | no such gate |
| - and the claim was true as well | 0 of 0 | no such gate |
| False rejection: checks that failed on a right program | 5 of 30 | 15 of 69 |
| Turns, when solved: median (range) | 9 (5 to 20) | 4 (2 to 8) |
| Tokens read and written, when solved | 185,537 (56,233 to 755,599) | 50,104 (18,149 to 86,555) |
| Tokens written, when solved | 16,938 (5,150 to 67,424) | 8,368 (3,144 to 19,191) |
| Seconds, when solved | 126 (31 to 695) | 50 (18 to 120) |
| Cost per run, all runs | $0.018 | $0.007 |

Ratchet / Python, medians:

| Task | First version right | Tokens | Tokens written | Seconds |
|---|---|---|---|---|
| `calc` | 5 of 5 / 5 of 5 | 327,055 / 69,174 | 33,941 / 14,514 | 162 / 72 |
| `busiest` | 5 of 5 / 5 of 5 | 196,003 / 33,405 | 16,929 / 6,252 | 137 / 41 |
| `pack` | 5 of 5 / 5 of 5 | 71,325 / 34,149 | 5,716 / 4,172 | 37 / 26 |
| `notes` | 2 of 5 / 5 of 5 | 260,604 / 60,652 | 17,368 / 11,559 | 84 / 56 |

**What this shows**

- **No difference in correctness.** Both languages solved everything, and no agent delivered a silent bug. The tasks were too easy for this model to tell the languages apart. 20 of 20 only says that the true failure rate is probably below 14% (95% confidence), for each of them.
- **Python is cheaper by a wide margin**: about a quarter of the tokens, half of the tokens written, and 40% of the time and cost. Part of that is the spec, which Python agents don't need and Ratchet agents read again from cache on every turn. The rest is more turns and more thinking: the programs themselves are about the same size (median bytes, Ratchet / Python: `calc` 5,735 / 5,994, `busiest` 2,511 / 2,302, `pack` 1,520 / 1,481, `notes` 1,735 / 2,589).
- **Python was right the first time more often.** All 3 wrong first versions in Ratchet are effect errors in `notes`: a missing `?`, or `run_cmd` inside `attempt`. The checker named the line each time, and all 3 were repaired.
- **`ratchet check` refused a right program in 5 of 30 checks**, always because a helper function fails on arguments that the program never passes, like `peek([], -1)`. For Python it was 15 of 69: 13 times `pytest`, so a wrong test, and twice `mypy`.
- **Two of 20 Ratchet agents never ran `check` on a program that fails it.** They ran the program and were content. The programs were right.
- **No agent used `ratchet patch`.** All 20 edited the file with `sed` or wrote it again. The feature the language is built around played no part in these numbers.

### With the claim gate

Because of the last point, 10 more runs were added afterwards. The prompt is the same plus one sentence: "Change functions that already exist only through `ratchet patch`, with the claim that fits the task; don't edit them in the file."

| | `busiest` edited freely | `busiest` through `patch` | `pack` edited freely | `pack` through `patch` |
|---|---|---|---|---|
| Final version passes all hidden tests | 5 of 5 | 5 of 5 | 5 of 5 | 5 of 5 |
| False rejection: right edits refused by `patch` | 0 of 0 | 7 of 19 | 0 of 0 | 1 of 8 |
| - and the claim was true as well | 0 of 0 | 5 of 19 | 0 of 0 | 0 of 8 |
| Turns, when solved: median (range) | 9 (8 to 10) | 16 (9 to 19) | 6 (5 to 8) | 8 (7 to 13) |
| Tokens read and written, when solved | 196,003 (177,332 to 325,194) | 544,941 (157,584 to 622,642) | 71,325 (56,233 to 108,636) | 114,892 (79,128 to 203,950) |
| Cost per run, all runs | $0.017 | $0.024 | $0.006 | $0.009 |

- The gate refused 8 right edits out of 27 patches. In 3 of them the claim was wrong and the refusal deserved: two `@faster` edits that were no faster than the version they replaced, and an `@extend` that changed an existing result. **The other 5 are false rejections, all with the same reason**: "no input reached these edited lines", because of a guard that is never needed, like the fallback in `get(counts, user) ?? 0`. With each guard turned into a trap, 4,000 random logs never set one off.
- All three agents concerned got their edit through by **deleting the guard**. The rule for untested lines pushes agents to remove defensive code, which is not what it is for.
- On `busiest` the gate doubled the turns and nearly tripled the tokens. It found no bug in return, because no agent made one.

### The gate misses the bug of this benchmark

`pack` breaks when 29 becomes 30 in `run < 29`. Submitted as `@same`, that edit is **accepted**, with `--effort 10` too, and so is a change to 12. No generated text has a run that long, and the rule for untested lines doesn't notice: in `a && b && c` it doesn't report that `b` was never false. Written as an `if` of its own, the condition is reported and the edit refused. This is not fixed yet, so that the runs above and the toolchain in this commit belong together.

### Limits of this comparison

- One model, four tasks, five repeats. The tasks were written by the author of Ratchet, who also knew what the gate checks.
- The model has seen a great deal of Python and no Ratchet. That is the real situation, but it isn't a comparison of the languages alone.
- `calc-ratchet-2` waited for input that never came. The agent went on after two minutes, but its 695 seconds are mostly waiting. Commands have had an empty standard input since then.
- `notes-ratchet-5` and `busiest-ratchet-patch-1` have no token count. The harness kept only the last of two answers; it now adds them up. Turns were restored from the transcript, the cost is right, and both runs are among the longer ones, so the medians for Ratchet are slightly too low.
- Other runs may differ: models don't answer the same way twice. `report` grades the saved programs and gives the same table every time, apart from the odd time limit on a slow machine.

## Dry runs

`calc` was run once per language before the batch, twice. The first try was thrown away: `ratchet` was not on the agent's PATH, its `/tmp` was emptied between commands, and nothing said which tools exist. The Ratchet agent took 15 turns instead of 6 because of that. Neither dry run is in the results.
