import random
import subprocess
import sys

from main import busiest


def reference(times, users, window):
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


def test_examples() -> None:
    assert busiest([], [], 5) == (0, -1)
    assert busiest([10], ["a"], 0) == (1, 0)
    assert busiest([10], ["a"], -1) == (0, -1)
    assert busiest([1, 2, 3], ["a", "b", "a"], 1) == (2, 1)
    assert busiest([5, 1, 1], ["x", "a", "b"], 0) == (2, 1)
    assert reference([5, 1, 1], ["x", "a", "b"], 0) == (2, 1)


def test_matches_reference_random() -> None:
    rng = random.Random(1)
    for _ in range(3000):
        n = rng.randint(0, 25)
        times = [rng.randint(-10, 30) for _ in range(n)]
        users = [rng.choice(["", " ", "a", "b", "c", "a b", "A"]) for _ in range(n)]
        window = rng.randint(-3, 15)
        assert busiest(times, users, window) == reference(times, users, window), (times, users, window)


def run(text: str) -> str:
    return subprocess.run(
        [sys.executable, "main.py"], input=text, capture_output=True, text=True, check=True
    ).stdout


def test_program_io() -> None:
    assert run("10\n1 a\n5 b\n\n12 a\n") == "2 1\n"
    assert run("0\n3 a\n") == "1 0\n"
    assert run("-1\n3 a\n") == "0 -1\n"
    assert run("5\n") == "0 -1\n"


def test_large_is_fast() -> None:
    import time as clock

    rng = random.Random(2)
    times = [rng.randint(0, 10**6) for _ in range(200_000)]
    users = [f"u{rng.randint(0, 5000)}" for _ in range(200_000)]
    t0 = clock.time()
    busiest(times, users, 1000)
    assert clock.time() - t0 < 3
