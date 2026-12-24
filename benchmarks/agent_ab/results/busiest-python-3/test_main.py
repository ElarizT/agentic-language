import random
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from main import busiest  # noqa: E402


def reference(times, users, window):
    # Direct transcription of the original quadratic implementation.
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


def test_empty():
    assert busiest([], [], 5) == (0, -1)


def test_negative_window():
    assert busiest([1, 2], ["a", "b"], -1) == (0, -1)


def test_basic():
    assert busiest([0, 1, 2], ["a", "b", "a"], 10) == (2, 1)


def test_window_zero_and_ties():
    assert busiest([5, 5, 5], ["a", "b", "a"], 0) == (2, 0)
    assert busiest([5, 5, 5], ["a", "a", "a"], 0) == (1, 0)


def test_first_index_of_max_in_log_order():
    # Max reached first at time 10 (log position 2), but position 0 at time 100 also sees 2.
    times = [100, 101, 10, 11]
    users = ["x", "y", "a", "b"]
    assert busiest(times, users, 1) == reference(times, users, 1)


def test_empty_user_and_spaces():
    assert busiest([1, 1, 2], ["", "a b", ""], 5) == reference([1, 1, 2], ["", "a b", ""], 5)


def test_negative_and_huge_values():
    times = [-10**30, -10**30 + 1, 10**30]
    users = ["a", "b", "c"]
    assert busiest(times, users, 10**40) == reference(times, users, 10**40)
    assert busiest(times, users, 5) == reference(times, users, 5)


def test_random_against_reference():
    rng = random.Random(1)
    for _ in range(3000):
        n = rng.randint(0, 25)
        times = [rng.randint(-8, 12) for _ in range(n)]
        users = [rng.choice(["", "a", "b", "c", "a b", "d"]) for _ in range(n)]
        window = rng.randint(-2, 8)
        assert busiest(times, users, window) == reference(times, users, window), (times, users, window)


def test_program_output_and_speed():
    n = 200_000
    rng = random.Random(7)
    lines = [str(rng.randint(0, 10**6)) + " u" + str(rng.randint(0, 50_000)) for _ in range(n)]
    data = "1000\n" + "\n".join(lines) + "\n"
    start = time.time()
    out = subprocess.run([sys.executable, str(Path(__file__).parent / "main.py")],
                         input=data, capture_output=True, text=True, check=True).stdout
    assert time.time() - start < 5
    assert out.split()[0].isdigit()
