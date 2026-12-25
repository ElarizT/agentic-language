# Agent Race

Two real Claude agents race side by side to fix the same buggy Python app. You watch cost, tokens,
turns, time and test results change live.

- **Plain Agent** can read files, edit files and run pytest.
- **Diff-Guard Agent** has the same model, tools and task. The one difference: each edit is tried
  against the old test suite first, and an edit that breaks an old test is rejected.

## Run it

You need [uv](https://docs.astral.sh/uv/) and an [Anthropic API key](https://platform.claude.com/).

```bash
export ANTHROPIC_API_KEY=sk-ant-...
uv run agent-race
```

This opens http://localhost:8765. Press **Start Race**. Pass `--no-open` to skip opening the browser.

## Settings

| Variable | Default | What it does |
|---|---|---|
| `RACE_MODEL` | `claude-opus-5-6` | Model for both lanes. The default needs 30-day data retention on your account. |
| `RACE_LANE_CAP_USD` | `0.50` | Most one lane can spend in a race |
| `RACE_EFFORT` | `medium` | `low`, `medium`, `high`, `xhigh` or `max` |
| `RACE_PORT` | `8765` | Port |
| `RACE_PRICE` | none | `input,output` in dollars per million tokens, for a model not in `config.py` |

**The cap is checked before each request, not after.** The app works out the most the next request
could cost and limits the reply length to fit. A lane therefore stops a little below the cap, never
above it. Prices are in `src/agent_race/config.py`, last checked on 2026-12-25. If Anthropic changes
a price, update it there, because the cap relies on it.

## Record a video

Every completed race is saved to `traces/race-<date>-<time>.jsonl`. **Replay Last Race** plays the
newest one at 1x, 4x or 8x and makes no API calls. A race of 2 min 40 s takes 20 seconds at 8x. Put
the browser in full screen on a 16:9 display. The page scales to fit.

Races that you stop, or that hit an API error, are saved as `.incomplete.jsonl` and never replayed.

## What the numbers mean

- **Cost and Tokens** come from the API's own usage counts. Tokens include cached ones. While a reply
  is streaming, its output is estimated, then corrected when the reply ends.
- **Turns** is the number of API requests.
- **Finish line:** a lane ends the moment all 12 tests pass. An agent that stops before that shows
  how far it got.
- **`scoreboard:` lines** in the plain lane are the app checking the code after an edit, so that a
  regression shows at once. The agent isn't told the result. It sees test results only when it runs
  pytest itself.
- **"Fails in a row"** counts rejected edits, failed edits, edits that break a passing test, and
  pytest runs that are no better than the one before.

## The task

`tasks/billing_bug/` is a small invoicing module with six bugs, 6 old tests that pass and 6 new ones
that fail. Two of the obvious fixes each break an old test:

- Rounding half a cent up everywhere breaks late fees, which must round to the even cent.
- Taxing the discounted amount everywhere breaks reprints of 2024 invoices.

Both agents get the same issue text and can read every test, so a careful agent can avoid both. Some
races will have no regression at all, and the guard lane won't always win.

## Good to know

- The agents' code runs on your machine, in temporary folders that are deleted afterwards. The agents
  have no shell and can only edit `billing.py`, and their code never sees your API key. It isn't a
  full sandbox, though.
- Run the project's own checks with `uv run pytest`.
