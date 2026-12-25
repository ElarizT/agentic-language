"""What `list` prints."""
from jobs import Queue


def rows(queue: Queue) -> list[str]:
    """A line for each job, in the order in which they were added; the names are cut to 12 characters."""
    out = []
    for job, state in queue.jobs.items():
        if state == "leased":
            state = f"leased {queue.holder(job)}"
        out.append(f"{job[:12]} {state}")
    return out
