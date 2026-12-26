# The Python test: is there anything here that justifies Ratchet v2?

**State: the 96 runs are under way.** The rule below was committed before the first run and hasn't changed since.

**4 runs were thrown away** ([discarded/](discarded/first4.md)) because of a fault in the harness: a note of the `claude` command makes agents use `python3 -I`, with which these programs can't start. Before the 96 fresh runs, two things were changed: one sentence in both prompts says to start the program as `python3 main.py` and never with `-I`, and the examples of `gate want` now show the command whose answer changed. The hidden tests were never run on the 4. Their $0.14 counts towards the cap.

Two setups change the same 12 Python programs. The only difference is the tool.

| Setup | What the agent is told |
|---|---|
| **A** | `pytest`, `mypy` and `hypothesis` are there. "When you change a function that exists, keep the old version and compare the two on many random inputs" (P+ of [pilot 2](../v2/PILOT2.md), word for word, after the sentence about `-I`) |
| **B** | The same tools, and [`gate`](../../../pygate/README.md): edits by line address, and after each edit a comparison with the old version |

These are the two ideas of [DESIGN_V2.md](../../../DESIGN_V2.md) that need no new language. If they don't help in Python, a compiler built around them is unlikely to pay off.

## The rule: GO or NO-GO

**GO only if all four hold.** Anything else is NO-GO: no compiler is written, and pygate remains the product.

| | Measured | GO needs |
|---|---|---|
| 1 | **Dollars** per right program, B / A | at most **0.90**, and the 95% interval ends below 1.00 |
| 2 | **Written tokens** per right program, thinking included, B / A | at most **0.85** |
| 3 | **Silent bugs**: the agent says DONE, and a hidden test fails | B at most **half** of A, **and at least 4 fewer** |
| 4 | **Right programs** | B at least as many as A |

[`rule.py`](rule.py) is this rule as code, and `trial.py report` prints its verdict.

- **Per right program** means all runs of a setup, failed ones too, divided by its right programs.
- **The interval** comes from drawing the runs again within each task and setup, 2,000 times.
- **Too few silent bugs in A means NO-GO.** With fewer than 4, rule 3 can't hold. Then these tasks can't show that safer edits are worth a language.
- **A run without a count of tokens or dollars** is left out together with its partner in the other setup. With fewer than 44 of 48 pairs the verdict is NO-GO, also if the cost cap is the reason.
- **Nothing is changed after the first run**: no task, test, prompt or limit. If a fault in the harness forces a change, all runs before it are thrown away, and that is reported.
- **GO only allows the next step** of DESIGN_V2: a small compiler and 12 runs on 3 easy tasks. It doesn't show that v2 is better.

### How likely is GO?

Simulated with `rule.py power`. The rates and the spread between runs are guesses based on pilot 2.

| Silent bugs, A and B | A run of B costs 0.9 of A | 0.8 | 0.7 |
|---|---|---|---|
| 8% and 8% | 8% | 9% | 9% |
| 8% and 2% | 35% | 41% | 43% |
| 17% and 17% | 9% | 8% | 6% |
| 17% and 5% | 78% | 75% | 79% |
| 25% and 25% | 6% | 7% | 3% |
| 25% and 12% | 61% | 60% | 61% |
| 25% and 6% | 93% | 89% | 95% |
| 35% and 10% | 92% | 91% | 94% |

- **If B prevents no silent bugs, GO still comes out by luck in 3 to 9% of cases.**
- **If A fails as rarely as in pilot 2 (1 of 12, 8%), a real effect is missed more often than found.** How often A fails on the nine new tasks is unknown until it runs.

## Cost

| | |
|---|---|
| Runs | 12 tasks × 2 setups × 4 = **96**, `claude-haiku-5-5` |
| **Expected** | **$3 to $5** |
| **Hard cap** | **$6.00** for everything, the 4 discarded runs included |
| Limits for one run | $0.25, 60 steps, 45 minutes |
| Time | 5 to 6 hours, two runs at once |

- **Where the estimate comes from:** a P+ run cost $0.028 on average in pilot 2, which makes $2.70 for 96. The upper end allows for tasks that cost 1.7 times as much. What B costs isn't known.
- **How the cap works:** a run starts only if everything spent, plus $0.30 for each run under way, stays within $6.00. A run of unknown cost counts as $0.30. The program refuses a higher total. The cap could only be passed if a single run went over its own $0.25 limit by more than $0.05; the most seen so far is $0.002.
- **Time:** a P+ run took 6 minutes on average. In B, waiting for `gate` adds about 1 to 3 minutes.

### Order

1. The first 4 runs, then I read their transcripts, only to look for faults in the harness. This is done, and led to the discard above.
2. 96 fresh runs, without looking at results in between.
3. `trial.py report`, then the verdict and what caused each silent bug.

## Tasks

All twelve change what a program already does, and end with "Everything else stays as it is today."

| Task | Lines | What changes |
|---|---|---|
| `desk`, `leases`, `orders` | 253, 173, 281 | the three from [v2](../V2.md) that agents found hard |
| `returns` | 270 | losses take the newest pieces; returned pieces become new lots |
| `credit` | 207 | negative balances, fees, partial captures |
| `daybook` | 134 | spaces and quotes, order of lines in files, repeated items |
| `bills` | 321 | rounding per item, limits when sending, `pay` answers with what is owed |
| `rooms` | 259 | time for cleaning, higher prices in the evening, another choice of room |
| `league` | 245 | matches between equal teams decide, corrected results, deductions |
| `sheet` | 303 | powers, empty cells in areas, fixed references, rounding |
| `query` | 200 | an empty value means unknown, in every command |
| `wrap` | 178 | hanging indents, counted lists, long words, quotes |

Agents see `task.md`, the starting program and `tests/`. The hidden tests are in `cases.py`. Their answers are written by hand, or come from the old program or from a second implementation in `models.py`, never from the reference solution.

## Self-test, without a model

| Rule | Command | Result |
|---|---|---|
| 1. Each hidden test cites a sentence of its task | `check.py tasks` | 12 of 12 tasks |
| 2. Nothing that an agent sees holds the input of a hidden test | `check.py tasks` | 12 of 12 |
| 3. Reference and second implementation agree on 3,000 random inputs per task | `gen.py --n 3000` | 9 of 9 new tasks. In `credit`, 1,241 inputs are left out because the second implementation doesn't cover them |
| 4. The reference passes all hidden tests, the starting program doesn't | `check.py tasks` | 12 of 12 |
| 5. Both pass the visible tests | `check.py tasks` | 12 of 12 |
| 6. Hidden tests notice planted bugs | `check.py planted` | 891 of 891 that change an answer. 211 of them pass the visible tests |
| 7. In the jail, the reference goes in as files in A and through `gate` in B, is graded right, and `gate check` ends with OK | `stub.py solve` | 12 of 12 |
| 8. Only B has `gate`; the repository and other runs are hidden | `stub.py solve` | 12 of 12 |
| 9. The cap holds, nothing starts twice or without approval, and each way to fail is recognized | `stub.py faults` | 14 of 14 checks |

For rule 7 a script plays the agent. It needed 2 to 6 rounds of `gate check` until every wanted difference was claimed, because the longer comparison keeps finding rarer ones. **For a real agent each round is a turn, so this may eat up what `gate` saves.**

The answer of `gate` to the largest edit, `orders` in 31 places, has 417 tokens. For `bills` it is 150. The instructions of B are 290 tokens longer than those of A.

## What this test can't show

- **It isn't a test of Ratchet v2.** B leaves out "predict first" from the design, the part meant for bugs in new behavior.
- **One model, and one author** for the tasks, the hidden tests and `gate`. Nobody else has reviewed them.
- **`gate` was tried on all twelve tasks while it was being built.** That may favor B.
- **Four starting programs were seen before:** `returns`, `credit`, `daybook` and `bills` continue programs of the pilots.
- **Silent bugs are counted by the hidden tests.** The report also shows programs that pass them but break something old on a random input. The rule doesn't use that.

## Running it

```sh
python3 trial.py plan                       # the order and both prompts; starts nothing
python3 trial.py run --approved             # costs money, only after approval; goes on where it stopped
python3 trial.py report
```

It needs `pytest`, `mypy` and `hypothesis`. Results go to `runs/`.
