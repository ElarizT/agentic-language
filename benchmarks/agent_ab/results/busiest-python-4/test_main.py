import random
import subprocess
import sys
import time as _time
from pathlib import Path

from main import busiest


def reference(times: list[int], users: list[str], window: int) -> tuple[int, int]:
    best = 0
    where = -1
    for i in range(len(times)):
        seen: list[str] = []
        for j in range(len(times)):
            if times[j] <= times[i] and times[j] >= times[i] - window and users[j] not in seen:
                seen.append(users[j])
        if len(seen) > best:
            best = len(seen)
            where = i
    return best, where


def run(text: str) -> str:
    return subprocess.run(
        [sys.executable, str(Path(__file__).with_name("main.py"))],
        input=text, capture_output=True, text=True, check=True,
    ).stdout


def test_examples() -> None:
    assert busiest([], [], 5) == (0, -1)
    assert busiest([1], ["a"], 0) == (1, 0)
    assert busiest([1, 2, 3], ["a", "a", "a"], 10) == (1, 0)
    assert busiest([3, 1, 2], ["a", "b", "c"], 2) == (3, 0)
    assert busiest([1, 2], ["a", "b"], -1) == (0, -1)
    assert busiest([5, 5, 5], ["x", "y", "x"], 0) == (2, 0)
    assert busiest([10, 0], ["", "a b"], 100) == (2, 0)


def test_random_matches_reference() -> None:
    rng = random.Random(1)
    for _ in range(3000):
        n = rng.randint(0, 25)
        span = rng.choice([3, 10, 10**6, 10**30])
        times = [rng.randint(-span, span) for _ in range(n)]
        users = [rng.choice(["a", "b", "", "a ", "B", "é"]) for _ in range(n)]
        window = rng.choice([-3, -1, 0, 1, 2, 5, span, 2 * span, 10**40])
        assert busiest(times, users, window) == reference(times, users, window), (times, users, window)


def test_program_input_format() -> None:
    assert run("5\n1 a\n\n2 b\n3 a\n") == "2 1\n"
    assert run("0\n") == "0 -1\n"
    assert run("3\n7 x y\n8 y\n") == "2 1\n"


def test_large_is_fast() -> None:
    rng = random.Random(2)
    lines = ["1000"] + [f"{rng.randint(0, 10**9)} u{rng.randint(0, 50000)}" for _ in range(200_000)]
    text = "\n".join(lines) + "\n"
    start = _time.time()
    run(text)
    assert _time.time() - start < 5
    same = ["7"] + ["3 a"] * 200_000
    start = _time.time()
    assert run("\n".join(same) + "\n") == "1 0\n"
    assert _time.time() - start < 5
