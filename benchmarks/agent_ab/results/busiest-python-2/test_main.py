import random
import subprocess
import sys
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


def test_empty() -> None:
    assert busiest([], [], 5) == (0, -1)


def test_negative_window() -> None:
    assert busiest([1, 2, 3], ["a", "b", "c"], -1) == (0, -1)


def test_zero_window() -> None:
    assert busiest([1, 1, 2], ["a", "b", "a"], 0) == (2, 0)


def test_first_position_wins_on_tie() -> None:
    times = [10, 0, 1]
    users = ["a", "b", "c"]
    assert busiest(times, users, 100) == (3, 0)


def test_unordered_log() -> None:
    times = [100, 5, 3, 104, 1]
    users = ["x", "y", "y", "z", ""]
    assert busiest(times, users, 3) == reference(times, users, 3)


def test_empty_and_spaced_users() -> None:
    times = [1, 1, 1]
    users = ["", "a b", ""]
    assert busiest(times, users, 0) == reference(times, users, 0) == (2, 0)


def test_huge_values() -> None:
    big = 10**30
    times = [big, -big, big + 1]
    users = ["a", "b", "c"]
    assert busiest(times, users, 2 * big) == reference(times, users, 2 * big)


def test_random_against_reference() -> None:
    rng = random.Random(1)
    for _ in range(3000):
        n = rng.randint(0, 12)
        times = [rng.randint(-10, 20) for _ in range(n)]
        users = [rng.choice(["a", "b", "c", "", "d e"]) for _ in range(n)]
        window = rng.randint(-3, 15)
        assert busiest(times, users, window) == reference(times, users, window)


def test_program_io() -> None:
    main_py = Path(__file__).with_name("main.py")
    data = "5\n10 alice\n3 bob\n\n12 carol\n8 alice\n"
    out = subprocess.run(
        [sys.executable, "-I", str(main_py)], input=data, capture_output=True, text=True, check=True
    ).stdout
    times = [10, 3, 12, 8]
    users = ["alice", "bob", "carol", "alice"]
    assert out == "%d %d\n" % reference(times, users, 5)
