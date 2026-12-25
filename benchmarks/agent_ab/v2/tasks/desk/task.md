The program in the current directory keeps the tickets of a helpdesk. It reads a log of events from standard input, one per line, and answers each. `event` takes a line apart, `clock` reads and writes times, `hours` knows the working hours, `desk` holds the tickets, `report` answers questions, and `main` reads the log. The tests in `tests/` show what it does today.

Every event begins with its time: the day and the time of day. Day 0 is a Monday. A ticket has to be answered within a number of seconds of working time. Today the working hours are always the same: Monday to Friday from 09:00 to 17:00. That's still how the log begins, but now they can change:

- `T hours WEEKDAY SHIFT...` sets the shifts of a weekday, `mon` to `sun`, for all days after the day of T. The days up to then keep the hours that they had. An example is `4 10:30:00 hours sat 08:00-12:00 13:00-15:30`. Without any SHIFT, no shift begins on this weekday. The answer is `ok`, or `error: hours` if no weekday would have a shift any more; then nothing changes.
- A SHIFT is written `HH:MM-HH:MM`, and it can end at `24:00`. If its end is not later than its beginning, it ends on the next day. A shift belongs to the day on which it begins, also the part after midnight. Shifts can overlap; the time in which they do counts once.
- `T closed DAY` makes a day a holiday: no shift begins on it, whatever hours are set. The answer is `ok`, or `error: day` if DAY isn't later than the day of T.
- Open tickets follow the new hours. After a change, every answer is as if the new hours had been known from the beginning.
- The program goes through time second by second, and that's too slow. A log of 5,000 events has to be answered in 10 seconds, even if it covers 30 years and tickets have weeks or months to be answered.

A line that is written in a wrong way is `error: syntax`, as today. Everything else stays as it is today.
