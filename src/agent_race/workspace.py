"""One lane's private copy of the task, and the pytest runs against it."""

import ast
import asyncio
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

from .config import TASK_DIR

SUITES = {"old": "test_old_behavior.py", "new": "test_new_behavior.py"}
PYTEST_TIMEOUT = 30
MAX_OUTPUT_CHARS = 8000


class EditError(Exception):
    """An edit that can't be applied. The message goes back to the agent."""


@dataclass(frozen=True)
class TestRun:
    old: dict[str, bool]
    new: dict[str, bool]
    output: str

    @property
    def passed(self) -> int:
        return sum(self.old.values()) + sum(self.new.values())

    @property
    def all_passed(self) -> bool:
        return all(self.old.values()) and all(self.new.values())

    @property
    def score(self) -> str:
        return f"{sum(self.old.values())}/{len(self.old)} old, {sum(self.new.values())}/{len(self.new)} new"

    def broken_since(self, before: "TestRun") -> list[str]:
        was, now = {**before.old, **before.new}, {**self.old, **self.new}
        return [name for name in was if was[name] and not now[name]]


def test_names(suite: str) -> list[str]:
    tree = ast.parse((TASK_DIR / "tests" / SUITES[suite]).read_text())
    return [n.name for n in tree.body if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")]


def label(name: str) -> str:
    return name.removeprefix("test_").replace("_", " ")


def _pytest_env() -> dict[str, str]:
    # Agent-written code runs in this process, so it never sees the API key.
    env = {k: v for k, v in os.environ.items() if not k.startswith(("ANTHROPIC", "PYTEST", "PYTHON"))}
    return env | {"PYTHONDONTWRITEBYTECODE": "1", "NO_COLOR": "1"}


def _kill(proc) -> None:
    try:
        if os.name == "posix":
            os.killpg(proc.pid, signal.SIGKILL)
        else:
            proc.kill()
    except ProcessLookupError:
        pass


class Workspace:
    def __init__(self, lane: str):
        self._tmp = Path(tempfile.mkdtemp(prefix=f"agent-race-{lane}-")).resolve()
        self.root = self._tmp / "work"
        shutil.copytree(TASK_DIR, self.root, ignore=shutil.ignore_patterns("__pycache__", ".*"))

    def close(self) -> None:
        shutil.rmtree(self._tmp, ignore_errors=True)

    def files(self) -> list[str]:
        return sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob("*") if p.is_file())

    def _resolve(self, path: str) -> Path:
        try:
            target = (self.root / path).resolve()
            ok = target.is_relative_to(self.root) and target.is_file()
        except (OSError, ValueError):
            ok = False
        if not ok:
            raise EditError(f"No such file: {path}. Files: {', '.join(self.files())}")
        return target

    def read(self, path: str) -> str:
        return self._resolve(path).read_text()

    def propose(self, path: str, old: str, new: str) -> tuple[str, str]:
        """Check an exact-string edit and return (relative path, new file text)."""
        target = self._resolve(path)
        rel = target.relative_to(self.root).as_posix()
        if target.suffix != ".py" or rel.startswith("tests/"):
            raise EditError(f"{rel} is read-only. Only the application code can be edited.")
        text = target.read_text()
        count = text.count(old) if old else 0
        if count != 1:
            raise EditError(f"old_string must match exactly once in {rel}, but it matches {count} times.")
        if old == new:
            raise EditError("old_string and new_string are the same.")
        return rel, text.replace(old, new)

    def write(self, rel: str, text: str) -> None:
        (self.root / rel).write_text(text)

    async def run_tests(self, override: dict[str, str] | None = None) -> TestRun:
        """Run all 12 tests in a throwaway copy, with `override` files swapped in.

        The tests always come from the task folder, so nothing can edit them.
        """
        scratch = Path(tempfile.mkdtemp(prefix="run-", dir=self._tmp))
        try:
            run_dir = scratch / "app"
            shutil.copytree(self.root, run_dir)
            for rel, text in (override or {}).items():
                (run_dir / rel).write_text(text)
            shutil.rmtree(run_dir / "tests")
            shutil.copytree(TASK_DIR / "tests", run_dir / "tests", ignore=shutil.ignore_patterns("__pycache__"))
            report = scratch / "report.xml"
            output = await self._pytest(run_dir, report)
            passed = _passed_tests(report)
        finally:
            shutil.rmtree(scratch, ignore_errors=True)
        return TestRun(
            old={name: ("old", name) in passed for name in test_names("old")},
            new={name: ("new", name) in passed for name in test_names("new")},
            output=output,
        )

    async def _pytest(self, run_dir: Path, report: Path) -> str:
        proc = await asyncio.create_subprocess_exec(
            sys.executable, "-m", "pytest", *(f"tests/{f}" for f in SUITES.values()),
            "-q", "--tb=short", "--no-header", "-p", "no:cacheprovider",
            f"--rootdir={run_dir}", f"--junitxml={report}",
            cwd=run_dir, env=_pytest_env(), start_new_session=True,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        )  # fmt: skip
        try:
            raw, _ = await asyncio.wait_for(proc.communicate(), PYTEST_TIMEOUT)
        except TimeoutError:
            _kill(proc)
            await proc.wait()
            report.unlink(missing_ok=True)
            return f"pytest was stopped after {PYTEST_TIMEOUT} seconds. Is there an endless loop?"
        except asyncio.CancelledError:
            _kill(proc)
            raise
        text = "\n".join(
            line for line in raw.decode(errors="replace").splitlines() if "generated xml file" not in line
        ).replace(f"{run_dir}{os.sep}", "")
        if len(text) > MAX_OUTPUT_CHARS:
            text = "[earlier output cut]\n" + text[-MAX_OUTPUT_CHARS:]
        return text


def _passed_tests(report: Path) -> set[tuple[str, str]]:
    try:
        cases = ET.parse(report).iter("testcase")
        suites = {Path(f).stem: suite for suite, f in SUITES.items()}
        return {
            (suites.get(case.get("classname", "").rsplit(".", 1)[-1], ""), case.get("name", ""))
            for case in cases
            if not any(child.tag in ("failure", "error", "skipped") for child in case)
        }
    except (OSError, ET.ParseError):
        return set()  # pytest died before reporting, so nothing passed
