import random
import subprocess
import sys
import time
from pathlib import Path

from main import busiest

HERE = Path(__file__).parent


def reference(times: list[int], users: list[str], window: int) -> tuple[int, int]:
    """The original brute-force implementation, used as the oracle."""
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


def run(stdin: str) -> str:
    result = subprocess.run(
        [sys.executable, "-I", str(HERE / "main.py")],
        input=stdin, capture_output=True, text=True, check=True,
    )
    return result.stdout


def test_examples() -> None:
    assert busiest([], [], 5) == (0, -1)
    assert busiest([10], ["a"], 0) == (1, 0)
    assert busiest([10], ["a"], -1) == (0, -1)
    assert busiest([1, 2, 3], ["a", "b", "a"], 1) == (2, 1)
    assert busiest([5, 1, 3], ["x", "y", "z"], 10) == (3, 0)


def test_order_and_ties() -> None:
    # Same count reached first at log position 2 (time 3), not at the sorted-first event.
    assert busiest([3, 1, 2, 1], ["a", "b", "c", "d"], 5) == reference([3, 1, 2, 1], ["a", "b", "c", "d"], 5)
    assert busiest([3, 3, 1], ["a", "a", "b"], 0) == reference([3, 3, 1], ["a", "a", "b"], 0)
    t = [9, 1, 5, 5, 2]
    u = ["a", "b", "c", "b", "a"]
    assert busiest(t, u, 4) == reference(t, u, 4)


def test_matches_reference_random() -> None:
    rng = random.Random(1)
    for _ in range(3000):
        n = rng.randint(0, 25)
        times = [rng.randint(-10, 30) for _ in range(n)]
        users = [rng.choice(["", "a", "b", "c", "A", " x", "é"]) for _ in range(n)]
        window = rng.randint(-3, 15)
        assert busiest(times, users, window) == reference(times, users, window), (times, users, window)


def test_cli_matches_original_format() -> None:
    assert run("5\n1 a\n2 b\n") == "2 1\n"
    assert run("0\n\n3 x\n") == "1 0\n"
    assert run("-1\n1 a\n") == "0 -1\n"


def test_large_is_fast() -> None:
    rng = random.Random(2)
    n = 200_000
    lines = [str(rng.randint(0, 10**9)) + " u" + str(rng.randint(0, 50000)) for _ in range(n)]
    stdin = "1000000\n" + "\n".join(lines) + "\n"
    start = time.perf_counter()
    run(stdin)
    assert time.perf_counter() - start < 5
    assert busiest([0] * n, ["q"] * n, 0) == (1, 0)
    assert busiest([7] * n, ["q"] * n, 3) == (1, 0)


def test_cli_matches_original_program() -> None:
    rng = random.Random(3)
    for _ in range(200):
        n = rng.randint(0, 30)
        lines = [str(rng.randint(-5, 20)) + " " + rng.choice(["a", "b", "c", ""]) for _ in range(n)]
        stdin = str(rng.randint(-2, 8)) + "\n" + "\n".join(lines) + ("\n" if lines else "")
        orig = subprocess.run([sys.executable, "-I", "/tmp/orig_main.py"], input=stdin,
                              capture_output=True, text=True)
        assert run(stdin) == orig.stdout, stdin
