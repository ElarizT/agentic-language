# Ratchet against Python, written by the same small model

```sh
cargo build --release
python3 benchmarks/agent_ab/ab.py selftest                         # half a minute, no model
python3 benchmarks/agent_ab/ab.py run --reps 5 --jobs 3            # 40 agents
python3 benchmarks/agent_ab/ab.py report                           # grade the saved programs, print the tables
```

`run` needs the `claude` command, signed in. `selftest` and `report` don't use a model. All of it needs Linux with user namespaces or root, `pytest` and `mypy`.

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
- **False rejection, `patch`**: the gate refused an edit. The edit is then applied as `@change`, which makes no promise about behavior. If that program passes every hidden test, the refusal was wrong.
- **False rejection, checks**: `ratchet check`, or `pytest` or `mypy`, failed on a program that passes every hidden test. For Python that is mostly a wrong test that the agent wrote itself.
- **Tokens** include everything the model reads again on each turn, most of it from cache. Medians are over the runs that were solved.

Every run leaves a folder in `results/`: the transcript, each shell command with exit code and time (`commands.jsonl`), each call of a tool (`tools.jsonl`), every version of the program, every patch with the gate's answer, and `run.json` with turns, tokens, seconds and cost.

## Dry runs

`calc` was run once per language before the batch, twice. The first try was thrown away: `ratchet` was not on the agent's PATH, its `/tmp` was emptied between commands, and nothing said which tools exist. The Ratchet agent took 15 turns instead of 6 because of that. Neither dry run is in the results.
