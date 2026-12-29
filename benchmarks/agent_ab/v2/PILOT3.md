# Pilot 3: does `oopsie edit` close the gap in cost?

**Written before the first run.** Results will be added below and nothing above them changed.

In [pilot 2](PILOT2.md), a right program cost $0.155 in Oopsie (then Ratchet, through `patch`) and $0.030 in Python with agents that compare old and new. Since then Oopsie has [`show` and `edit`](../../../SPEC.md): edits by line address, never refused for what they do, and a short list of what became different. No agent has used them.

| Arm | What the agent is told |
|---|---|
| **P+** | Python; keep the old version and compare the two on random inputs. Word for word pilot 2, plus the sentence of [v3](../v3/README.md) about `python3 -I` |
| **O** | Oopsie; read the program with `oopsie show`, change it with `oopsie edit` |

The six tasks of pilot 2 with their hidden tests, 2 runs per task and arm: **24 runs** of `claude-haiku-5-5`. At most 60 turns, $0.25 and 45 minutes per run, as before. `python3 pilot3.py plan` prints the order and both prompts.

**Cost.** Expected: under $2. **The cap is $2.50**, checked before each start with $0.30 kept free for every run under way. What isn't known counts as $0.30.

**How it will be read**

| Dollars per right program, O / P+ | Meaning |
|---|---|
| at most 1.25 | The gap is closed, as far as 24 runs can tell. A larger test is worth its price |
| 1.25 to 2.5 | `edit` helps and is not enough |
| above 2.5 | `edit` didn't solve it (pilot 2: 5.2) |

- Silent bugs are reported and decide nothing: 12 runs per arm can't tell 1 from 3.
- The tasks are not new to the *tool*: its report was tried on patches and reference solutions of these six tasks. The agents have never seen them. This can favor O.
- After the first 4 runs I read the transcripts for faults of the harness. If one forces a change, all runs before it are thrown away, their cost counts towards the cap, and that is reported. Agents that struggle with Oopsie are no fault of the harness, and nothing is changed for them.
