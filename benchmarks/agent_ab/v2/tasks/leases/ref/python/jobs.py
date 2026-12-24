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
        self.jobs: dict[str, str] = {}      # each job is "waiting", "leased", "done" or "dead"
        self.waiting: list[str] = []        # the first one is the next to be taken
        self.leases: list[Lease] = []       # the lease with the number 1 comes first
        self.tries: dict[str, int] = {}     # for jobs with a limit: at most so many leases
        self.left: dict[str, int] = {}      # and how many of them are left

    def tick(self, time: int) -> None:
        self.now = max(self.now, time)
        self.expire()

    def add(self, job: str, tries: int | None = None) -> str:
        if job in self.jobs:
            raise Refused("exists")
        if tries is not None:
            self.tries[job] = self.left[job] = tries
        self.back(job)
        return "ok"

    def back(self, job: str) -> None:
        self.jobs[job] = "waiting"
        self.waiting.append(job)

    def expire(self) -> None:
        """End the leases whose time is over, the oldest first."""
        over = [l for l in self.leases if l.open and l.until <= self.now]
        for lease in sorted(over, key=lambda l: l.until):
            self.end(lease)

    def end(self, lease: Lease) -> None:
        """End a lease without `done`."""
        lease.open = False
        if self.left.get(lease.job) == 0:
            self.jobs[lease.job] = "dead"
        else:
            self.back(lease.job)

    def revive(self, job: str) -> str:
        if self.jobs.get(job) != "dead":
            raise Refused("job")
        self.left[job] = self.tries[job]
        self.back(job)
        return "ok"

    def take(self, worker: str) -> str:
        if not self.waiting:
            return "none"
        job = self.waiting.pop(0)
        self.jobs[job] = "leased"
        if job in self.left:
            self.left[job] -= 1
        self.leases.append(Lease(worker, job, self.now + SECONDS))
        return f"lease {len(self.leases)} {job}"

    def find(self, worker: str, text: str) -> Lease:
        """The lease that an answer is about."""
        n = number(text)
        if not 1 <= n <= len(self.leases):
            raise Refused("lease")
        lease = self.leases[n - 1]
        if lease.worker != worker or not lease.open:
            raise Refused("lease")
        return lease

    def done(self, worker: str, text: str) -> str:
        lease = self.find(worker, text)
        lease.open = False
        self.jobs[lease.job] = "done"
        return "ok"

    def fail(self, worker: str, text: str) -> str:
        self.end(self.find(worker, text))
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
