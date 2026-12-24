"""What `list` prints."""
from jobs import Queue

NAME = 12           # how many characters of a name `list` shows


def rows(queue: Queue) -> list[str]:
    """A line for each job, in the order in which they were added."""
    out = []
    for job, state in queue.jobs.items():
        if state == "leased":
            state = f"leased {queue.holder(job)}"
        out.append(f"{job[:NAME]} {state}")
    return out
