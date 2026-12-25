"""The jobs, and who works on them."""
from dataclasses import dataclass

from event import Refused, number

SECONDS = 30        # how long a lease lasts


@dataclass
class Lease:
    worker: str
    job: str
    until: int
    open: bool = True


class Queue:
    def __init__(self) -> None:
        self.now = 0
        # each job is "waiting", "leased", "done" or "dead"
        self.jobs: dict[str, str] = {}
        self.waiting: list[str] = []        # the first one is the next to be taken
        self.leases: list[Lease] = []       # the lease with the number 1 comes first
        self.limit: dict[str, int | None] = {}   # how many leases a job may have; None is no limit
        self.used: dict[str, int] = {}           # how many leases the job has had so far

    def tick(self, time: int) -> None:
        """Move the clock on, and end the leases whose time is over."""
        self.now = max(self.now, time)
        self.expire()

    def add(self, job: str, tries: str | None = None) -> str:
        if job in self.jobs:
            raise Refused("exists")
        self.limit[job] = None if tries is None else int(tries)
        self.used[job] = 0
        self.back(job)
        return "ok"

    def back(self, job: str) -> None:
        self.jobs[job] = "waiting"
        self.waiting.append(job)

    def release(self, job: str) -> None:
        """A lease on the job has ended without done: the job waits again, or is dead if no tries are left."""
        limit = self.limit[job]
        if limit is not None and self.used[job] >= limit:
            self.jobs[job] = "dead"
        else:
            self.back(job)

    def revive(self, job: str) -> str:
        if self.jobs.get(job) != "dead":
            raise Refused("job")
        self.used[job] = 0
        self.back(job)
        return "ok"

    def expire(self) -> None:
        """End the leases whose time is over, the one that ended first first."""
        over = [l for l in self.leases if l.open and l.until <= self.now]
        for lease in sorted(over, key=lambda l: l.until):
            lease.open = False
            if self.jobs[lease.job] == "leased":
                self.release(lease.job)

    def take(self, worker: str) -> str:
        if not self.waiting:
            return "none"
        job = self.waiting.pop(0)
        self.jobs[job] = "leased"
        self.used[job] += 1
        self.leases.append(Lease(worker, job, self.now + SECONDS))
        return f"lease {len(self.leases)} {job}"

    def find(self, worker: str, text: str) -> Lease:
        """The lease that an answer is about; it must be live and belong to the worker."""
        n = number(text)
        if not 1 <= n <= len(self.leases):
            raise Refused("lease")
        lease = self.leases[n - 1]
        if lease.worker != worker or not lease.open or lease.until <= self.now:
            raise Refused("lease")
        return lease

    def done(self, worker: str, text: str) -> str:
        lease = self.find(worker, text)
        lease.open = False
        self.jobs[lease.job] = "done"
        self.waiting = [job for job in self.waiting if job != lease.job]
        return "ok"

    def fail(self, worker: str, text: str) -> str:
        lease = self.find(worker, text)
        lease.open = False
        if self.jobs[lease.job] == "leased":
            self.release(lease.job)
        return "ok"

    def beat(self, worker: str, text: str) -> str:
        lease = self.find(worker, text)
        lease.until = self.now + SECONDS
        return "ok"

    def holder(self, job: str) -> str:
        """Who has the job now."""
        for lease in reversed(self.leases):
            if lease.job == job:
                return lease.worker
        return "nobody"
