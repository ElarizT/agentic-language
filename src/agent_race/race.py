"""Runs both lanes at once and records every event to a .jsonl trace."""

import asyncio
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import anthropic

from .agent import Lane
from .config import TRACE_DIR, Settings
from .workspace import label, test_names

LANES = (("plain", False), ("guard", True))


class Race:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.id = datetime.now().strftime("race-%Y%m%d-%H%M%S")
        self.events: list[dict] = []
        self.running = True
        self._changed = asyncio.Condition()
        self._t0 = time.monotonic()
        TRACE_DIR.mkdir(exist_ok=True)
        # The name changes to race-*.jsonl only when the race completes.
        self._path = TRACE_DIR / f"{self.id}.partial.jsonl"
        self._file = self._path.open("x", encoding="utf-8")
        self._task: asyncio.Task | None = None

    @property
    def elapsed(self) -> float:
        return time.monotonic() - self._t0

    def emit(self, type: str, **data) -> None:
        event = {"t": round(self.elapsed, 3), "type": type, **data}
        self.events.append(event)
        self._file.write(json.dumps(event, ensure_ascii=False) + "\n")
        self._file.flush()
        asyncio.get_running_loop().create_task(self._notify())

    async def _notify(self) -> None:
        async with self._changed:
            self._changed.notify_all()

    async def follow(self, index: int = 0):
        """Yield (index, event) from `index` on, until the race is over."""
        while True:
            while index < len(self.events):
                yield index, self.events[index]
                index += 1
            if not self.running:
                return
            async with self._changed:
                await self._changed.wait_for(lambda: index < len(self.events) or not self.running)

    async def start(self) -> None:
        """Set up both lanes, then start the clock. Raises if the task can't be set up."""
        client = anthropic.AsyncAnthropic(timeout=300)
        lanes: list[Lane] = []
        try:
            for name, guard in LANES:
                lanes.append(Lane(name, guard=guard, settings=self.settings, client=client, emit=self.emit))
            await asyncio.gather(*(lane.prepare() for lane in lanes))
        except BaseException:
            self.running = False
            for lane in lanes:
                lane.workspace.close()
            self._file.close()
            self._path.unlink()
            raise
        self._t0 = time.monotonic()
        self.emit(
            "race_start",
            race_id=self.id,
            started_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            model=self.settings.model,
            effort=self.settings.effort if self.settings.request_options else None,
            lane_cap=self.settings.lane_cap,
            api_host=client.base_url.host,
            tests=test_catalog(),
        )
        self._task = asyncio.create_task(self._run(lanes, client))

    async def _run(self, lanes: list[Lane], client: anthropic.AsyncAnthropic) -> None:
        runs = [asyncio.create_task(lane.run()) for lane in lanes]
        try:
            outcomes = await asyncio.gather(*runs)
        except asyncio.CancelledError:
            for run in runs:
                run.cancel()
            outcomes = await asyncio.gather(*runs)
        completed = not {"error", "aborted"} & set(outcomes)
        self.emit("race_end", completed=completed, cost=round(sum(lane.budget.cost for lane in lanes), 6))
        self._file.close()
        suffix = ".jsonl" if completed else ".incomplete.jsonl"
        self._path.rename(TRACE_DIR / f"{self.id}{suffix}")
        self.running = False
        await self._notify()
        for lane in lanes:
            lane.workspace.close()
        await client.close()

    async def stop(self) -> None:
        if self._task and not self._task.done():
            self._task.cancel()
            await asyncio.wait([self._task])


def test_catalog() -> dict:
    return {suite: [{"id": n, "label": label(n)} for n in test_names(suite)] for suite in ("old", "new")}


def _read(path: Path) -> list[dict]:
    events = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            events.append(json.loads(line))
        except ValueError:
            break  # the server was killed in the middle of a line
    return events


def last_completed() -> Path | None:
    done = [p for p in TRACE_DIR.glob("race-*.jsonl") if p.name.count(".") == 1]
    return max(done, default=None, key=lambda p: p.name)


def load_last_completed() -> list[dict] | None:
    path = last_completed()
    return _read(path) if path else None


def recorded_spend() -> float:
    """Real spend over every trace on disk, unfinished races included."""
    total = 0.0
    for path in TRACE_DIR.glob("race-*.jsonl"):
        total += sum({e["lane"]: e["cost"] for e in _read(path) if e["type"] in ("usage", "lane_end")}.values())
    return total
