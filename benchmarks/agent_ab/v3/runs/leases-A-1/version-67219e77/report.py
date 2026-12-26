"""What `list` prints."""
from jobs import Queue


def rows(queue: Queue) -> list[str]:
    """A line for each job, in the order in which they were added."""
    out = []
    for job, state in queue.jobs.items():
        if state == "dead":
            pass
        elif state == "leased":
            state = f"leased {queue.holder(job)}"
        out.append(f"{job[:12]} {state}")
    return out
