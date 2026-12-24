The program in the current directory runs a queue of jobs for several workers. It reads a log of events from standard input, one per line, and answers each. `event` takes a line apart, `jobs` holds the queue, `report` prints them, and `main` reads the log. The tests in `tests/` show what it does today.

Every event begins with its time. Events can arrive late, so the clock always shows the highest time in the log so far. A worker that takes a job gets a numbered lease on it for 30 seconds, and `beat` makes a lease last until 30 seconds from now. A lease that lasts until T has ended when the clock shows T.

Fix this bug, and add a limit:

- Today a worker that answers too late is still heard. `done`, `fail` and `beat` may only count while the lease they name is live and belongs to this worker. A lease is no longer live when its time is over, or after `done` or `fail`. The answer is then `error: lease`, and nothing changes.
- When the time of a lease is over, its job goes back to the end of the queue at that moment, before anything else happens at that time or later. If this happens to several leases between two events, the one that ended first goes first. `list` shows such a job as waiting.
- `T add JOB TRIES` adds a job that is leased at most TRIES times. TRIES is a single digit from 1 to 9; anything else is `error: syntax`. When the last of these leases ends without `done`, the job is dead: no worker gets it any more, and `list` shows `JOB dead`. Without TRIES there is no limit, as today.
- `T revive JOB` puts a dead job at the end of the queue, with all of its tries again, and answers `ok`. If the job isn't dead or doesn't exist, the answer is `error: job`.
- `list` shows only the first 12 characters of the name of a job.

Everything else stays as it is today.
