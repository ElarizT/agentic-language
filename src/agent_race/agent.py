"""One lane: a real Claude agent loop with tools, a spend cap and, optionally, the guard."""

import asyncio
import difflib
import json
import time

import anthropic

from .config import Settings
from .workspace import EditError, TestRun, Workspace, label

MAX_TURNS = 40
MAX_OUTPUT_TOKENS = 32_000
MIN_OUTPUT_TOKENS = 1_024  # with less than this left there is no useful turn to buy
PROMPT_OVERHEAD_TOKENS = 2_000  # tool-use system prompt and message framing, rounded well up
LIVE_USAGE_INTERVAL = 0.15

SYSTEM = """\
You are a coding agent working in a small Python project. You can read files, make exact-string \
edits and run the tests.

Fix the application code so that the whole test suite passes: both tests/test_old_behavior.py, \
which covers behavior customers already rely on, and tests/test_new_behavior.py, which covers the \
fixes in the issue. The tests are read-only. Work until every test passes, then stop."""

GUARD_RULE = """

A diff guard protects this project. Before an edit is saved, the guard runs \
tests/test_old_behavior.py against it. If the edit would break any of those tests, it is rejected, \
the file stays as it was, and you get the failing tests back."""


def _tool(name: str, description: str, **params: str) -> dict:
    return {
        "name": name,
        "description": description,
        "input_schema": {
            "type": "object",
            "properties": {k: {"type": "string", "description": v} for k, v in params.items()},
            "required": list(params),
        },
    }


TOOLS = [
    _tool("read_file", "Read one file in the project.", path="Path relative to the project root."),
    _tool(
        "edit_file",
        "Replace one exact string in a file. old_string must appear exactly once.",
        path="Path relative to the project root.",
        old_string="Exact text to replace, including indentation.",
        new_string="Text to put in its place.",
    ),
    _tool("run_tests", "Run the whole pytest suite and return its output."),
]
TOOL_PARAMS = {t["name"]: t["input_schema"]["required"] for t in TOOLS}


class LaneStop(Exception):
    """The lane is over. `outcome` is finished, gave_up, cap, turn_limit or error."""

    def __init__(self, outcome: str, text: str):
        super().__init__(text)
        self.outcome, self.text = outcome, text


class Budget:
    """Books real usage and says how large the next request may be under the cap."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.cost = 0.0
        self.tokens = 0

    def max_tokens_for(self, prompt_bound: int) -> int:
        """Largest max_tokens whose worst-case cost still fits. Can be 0 or less.

        The worst case is that the whole prompt is billed as a cache write, the dearest input rate.
        """
        price = self.settings.price_for(prompt_bound)
        left = self.settings.lane_cap - self.cost - price.cost(cache_write=prompt_bound)
        return min(MAX_OUTPUT_TOKENS, int(left * 1_000_000 / price.output))

    def price(self, usage) -> tuple[float, int]:
        """Cost and token count of one API usage object."""
        write, read = usage.cache_creation_input_tokens or 0, usage.cache_read_input_tokens or 0
        prompt = usage.input_tokens + write + read
        cost = self.settings.price_for(prompt).cost(
            input=usage.input_tokens, cache_write=write, cache_read=read, output=usage.output_tokens
        )
        return cost, prompt + usage.output_tokens

    def book(self, cost: float, tokens: int) -> None:
        self.cost += cost
        self.tokens += tokens


class Lane:
    def __init__(self, name: str, *, guard: bool, settings: Settings, client: anthropic.AsyncAnthropic, emit):
        self.name, self.guard, self.settings, self.client = name, guard, settings, client
        self._emit = emit
        self.workspace = Workspace(name)
        self.original = {f: self.workspace.read(f) for f in self.workspace.files()}
        self.budget = Budget(settings)
        self.turns = 0
        self.state: TestRun | None = None  # results for the code as it is now
        self.last_pytest: int | None = None  # passes in the agent's previous run
        self.edits_since_pytest = 0
        self.fail_streak = 0
        self.prompt_bound = 0

    # --- events -----------------------------------------------------------

    def emit(self, type: str, **data) -> None:
        self._emit(type, lane=self.name, **data)

    def action(self, kind: str, text: str, tone: str = "info", *, failed: bool = False, **data) -> None:
        self.fail_streak += failed
        self.emit("action", kind=kind, text=text, tone=tone, streak=self.fail_streak if failed else 0, **data)

    def show_tests(self, run: TestRun, source: str) -> None:
        self.emit("tests", source=source, old=run.old, new=run.new)

    def show_usage(self, extra_cost: float = 0.0, extra_tokens: int = 0) -> None:
        self.emit(
            "usage",
            cost=round(self.budget.cost + extra_cost, 6),
            tokens=self.budget.tokens + extra_tokens,
            turns=self.turns,
            estimate=bool(extra_cost),
        )

    # --- lifecycle --------------------------------------------------------

    async def prepare(self) -> None:
        self.state = await self.workspace.run_tests()
        if not all(self.state.old.values()) or any(self.state.new.values()):
            raise RuntimeError(
                f"The task should start at 6/6 old, 0/6 new, but starts at {self.state.score}.\n{self.state.output}"
            )

    async def run(self) -> str:
        self.show_tests(self.state, "baseline")
        outcome, text = "aborted", "Stopped by hand"
        try:
            await self._loop()
        except LaneStop as stop:
            outcome, text = stop.outcome, stop.text
        except anthropic.AuthenticationError:
            outcome, text = "error", "The API rejected ANTHROPIC_API_KEY"
        except anthropic.NotFoundError:
            outcome, text = "error", f"The API has no model called {self.settings.model}"
        except anthropic.RateLimitError:
            outcome, text = "error", "Rate limited by the API"
        except anthropic.APIStatusError as e:
            outcome, text = "error", f"API error {e.status_code}: {e.message}"
        except anthropic.APIConnectionError:
            outcome, text = "error", "Lost the connection to the API"
        except asyncio.CancelledError:
            pass  # stopped by hand: still book and report what was spent
        except Exception as e:
            outcome, text = "error", f"{type(e).__name__}: {e}"
        self.emit(
            "lane_end",
            outcome=outcome,
            text=text[:300],
            passed=self.state.passed,
            cost=round(self.budget.cost, 6),
            tokens=self.budget.tokens,
            turns=self.turns,
            diff=self.diff(),
        )
        return outcome

    def diff(self) -> str:
        return "".join(
            line
            for f, before in self.original.items()
            for line in difflib.unified_diff(
                before.splitlines(True), self.workspace.read(f).splitlines(True), f"a/{f}", f"b/{f}"
            )
        )

    # --- agent loop -------------------------------------------------------

    async def _loop(self) -> None:
        system = SYSTEM + (GUARD_RULE if self.guard else "")
        files = "\n".join(f"- {f}" for f in self.workspace.files())
        messages = [{"role": "user", "content": f"{self.workspace.read('ISSUE.md')}\nProject files:\n{files}"}]
        # A token is never shorter than a byte, so bytes are a safe upper bound on tokens.
        self.prompt_bound = PROMPT_OVERHEAD_TOKENS + _size([system, TOOLS, messages])

        while self.turns < MAX_TURNS:
            max_tokens = self.budget.max_tokens_for(self.prompt_bound)
            if max_tokens < MIN_OUTPUT_TOKENS:
                raise self._cap_stop()
            response = await self._request(system, messages, max_tokens)

            for block in response.content:
                if block.type == "text" and block.text.strip():
                    self.action("say", " ".join(block.text.split())[:200], "quiet")

            if response.stop_reason == "end_turn":
                raise LaneStop("gave_up", "The agent stopped early")
            if response.stop_reason == "max_tokens":
                if max_tokens < MAX_OUTPUT_TOKENS:
                    raise self._cap_stop()
                raise LaneStop("error", "One reply hit the output limit")
            if response.stop_reason == "refusal":
                raise LaneStop("error", "The model declined to continue")
            if response.stop_reason != "tool_use":
                raise LaneStop("error", f"Unexpected stop: {response.stop_reason}")

            results = []
            for call in (b for b in response.content if b.type == "tool_use"):
                text, is_error = await self._call(call.name, call.input)
                results.append(
                    {"type": "tool_result", "tool_use_id": call.id, "content": text, "is_error": is_error}
                )
            messages += [{"role": "assistant", "content": response.content}, {"role": "user", "content": results}]
            usage = response.usage
            self.prompt_bound = (
                usage.input_tokens
                + (usage.cache_creation_input_tokens or 0)
                + (usage.cache_read_input_tokens or 0)
                + usage.output_tokens
                + _size(results)
                + 500
            )
        raise LaneStop("turn_limit", f"Turn limit of {MAX_TURNS} reached")

    def _cap_stop(self) -> LaneStop:
        return LaneStop("cap", f"Next turn could pass the ${self.settings.lane_cap:.2f} cap")

    async def _request(self, system: str, messages: list, max_tokens: int):
        """Send one request, ticking the counters as it streams and booking what it cost."""
        self.emit("status", text="thinking")
        started = None  # usage from message_start
        chars, last_tick = 0, 0.0
        done = False

        def seen() -> tuple[float, int]:
            # The API reports output tokens only at the end. Until then, count 4 characters as one.
            if started is None:
                return 0.0, 0
            return self.budget.price(
                started.model_copy(update={"output_tokens": max(started.output_tokens, chars // 4)})
            )

        try:
            async with self.client.messages.stream(
                model=self.settings.model,
                max_tokens=max_tokens,
                system=system,
                tools=TOOLS,
                messages=messages,
                cache_control={"type": "ephemeral"},
                **self.settings.request_options,
            ) as stream:
                async for event in stream:
                    if event.type == "message_start":
                        started = event.message.usage.model_copy()
                        self.turns += 1
                        self.show_usage(*seen())
                    elif event.type == "content_block_start":
                        block = event.content_block
                        self.emit("status", text=_status(block))
                    elif event.type == "content_block_delta":
                        delta = event.delta
                        chars += len(getattr(delta, "text", None) or getattr(delta, "partial_json", None) or "")
                        if time.monotonic() - last_tick >= LIVE_USAGE_INTERVAL and chars:
                            last_tick = time.monotonic()
                            self.show_usage(*seen())
                response = await stream.get_final_message()
            self.budget.book(*self.budget.price(response.usage))
            done = True
            self.emit(
                "turn",
                turn=self.turns,
                message_id=response.id,
                model=response.model,
                stop_reason=response.stop_reason,
                usage=response.usage.model_dump(exclude_none=True),
            )
            return response
        finally:
            if not done and started is not None:
                self.budget.book(*seen())  # cut off mid-reply, so the output count is an estimate
            self.show_usage()

    # --- tools ------------------------------------------------------------

    async def _call(self, name: str, args) -> tuple[str, bool]:
        """Run one tool call and return (result text, is_error)."""
        params = TOOL_PARAMS.get(name)
        if params is None:
            return f"Unknown tool: {name}", True
        if not isinstance(args, dict) or any(not isinstance(args.get(p), str) for p in params):
            self.action("error", f"{name}: incomplete call", "bad", failed=True)
            return f"{name} needs these string arguments: {', '.join(params)}", True
        if name == "read_file":
            return self._read(args["path"])
        if name == "edit_file":
            return await self._edit(args["path"], args["old_string"], args["new_string"])
        return await self._run_tests()

    def _read(self, path: str) -> tuple[str, bool]:
        try:
            text = self.workspace.read(path)
        except EditError as e:
            self.action("error", f"read {path}: not found", "bad")
            return str(e), True
        self.action("read", f"read {path}")
        return text or "(empty file)", False

    async def _edit(self, path: str, old: str, new: str) -> tuple[str, bool]:
        try:
            rel, text = self.workspace.propose(path, old, new)
        except EditError as e:
            self.action("error", f"edit {path} failed: {_short_reason(e)}", "bad", failed=True)
            return str(e), True

        added, removed = _line_counts(old, new)
        self.edits_since_pytest += 1
        detail = {"path": rel, "old_string": old, "new_string": new}
        self.action("edit", f"edit {rel}  +{added} \N{MINUS SIGN}{removed}", **detail)
        self.emit("status", text="guard checking edit" if self.guard else "saving edit")

        # Both lanes run the suite once per edit, so neither gets a time advantage.
        # Only the guard lane acts on the result or tells its agent about it.
        before, after = self.state, await self.workspace.run_tests({rel: text})
        broken_old = [t for t in after.broken_since(before) if t in after.old]

        if self.guard and broken_old:
            names = ", ".join(label(t) for t in broken_old)
            what = "breaks every old test" if len(broken_old) == len(after.old) else f"breaks {names}"
            self.action("guard", f"guard rejected edit: {what}", "bad", failed=True, blocked=broken_old)
            return (
                f"Edit rejected by the guard. {rel} was not changed. "
                f"These old tests would fail: {', '.join(broken_old)}\n\n{_old_failures(after)}"
            ), True

        self.workspace.write(rel, text)
        self.state = after
        if after.passed > before.passed:
            self.fail_streak = 0
        regressed = bool(after.broken_since(before))
        source, prefix = ("guard", "guard ok") if self.guard else ("check", "scoreboard")
        self.show_tests(after, source)
        self.action(source, f"{prefix}: {after.score}", "bad" if regressed else "quiet", failed=regressed)
        self._finish_if_done()
        return f"Edited {rel}." + (" The guard passed: no old test broke." if self.guard else ""), False

    async def _run_tests(self) -> tuple[str, bool]:
        self.emit("status", text="running pytest")
        run = await self.workspace.run_tests()
        self.state = run
        self.show_tests(run, "pytest")
        # A failed retry is a run after an edit that is no better than the run before it.
        failed = (
            not run.all_passed
            and self.edits_since_pytest > 0
            and self.last_pytest is not None
            and run.passed <= self.last_pytest
        )
        self.last_pytest, self.edits_since_pytest = run.passed, 0
        tone = "good" if run.all_passed else "bad" if not all(run.old.values()) else "warn"
        self.action("pytest", f"pytest: {run.score}", tone, failed=failed)
        self._finish_if_done()
        return run.output, False

    def _finish_if_done(self) -> None:
        if self.state.all_passed:
            raise LaneStop("finished", "All 12 tests pass")


def _size(value) -> int:
    return len(json.dumps(value, ensure_ascii=False).encode())


def _status(block) -> str:
    if block.type == "tool_use":
        return {"edit_file": "writing an edit", "run_tests": "running pytest"}.get(block.name, "reading")
    return "thinking" if block.type == "thinking" else "writing"


def _short_reason(error: EditError) -> str:
    text = str(error)
    for needle, short in (("matches 0", "text not found"), ("must match", "text not unique"), ("read-only", "read-only")):
        if needle in text:
            return short
    return "no such file" if text.startswith("No such file") else "no change"


def _line_counts(old: str, new: str) -> tuple[int, int]:
    diff = list(difflib.ndiff(old.splitlines(), new.splitlines()))
    return sum(d.startswith("+ ") for d in diff), sum(d.startswith("- ") for d in diff)


def _old_failures(run: TestRun) -> str:
    """The part of pytest's output about the old suite. The new suite's results stay out of it."""
    sections, keep = [], False
    old_names = set(run.old)
    for line in run.output.splitlines():
        if line.startswith("="):  # a new report section, such as the short summary
            keep = False
        elif line.startswith("_") and line.endswith("_"):  # header of one test's failure
            title = line.strip("_ ")
            keep = title in old_names or "test_old_behavior" in title
        if keep:
            sections.append(line)
    return "\n".join(sections)
