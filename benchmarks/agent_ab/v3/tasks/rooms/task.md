The program in the current directory books the meeting rooms of a house. It reads commands from standard input, one per line, and answers each. `command` takes a line apart, `plan` holds the rooms and bookings, `price` knows what they cost, `desk` carries out commands, `report` answers questions, and `main` reads the input. The tests in `tests/` show what it does today.

The rules for prices and for free rooms change:

- Between two bookings of a room there now have to be at least 15 minutes, to clean it. If both are by the same person, they can still follow each other directly. This holds for `book`, `find` and `move`. `free` isn't asked by anybody in particular, so it shows only rooms that are free for everybody. Midnight ends a day: what is on another day is never in the way.
- Half hours that begin at 18:00 or later cost half as much again, and so do all half hours on a Saturday or Sunday; there is no more than one such addition. Day 1 is a Monday. The half hours are counted from the beginning of the booking, as today. If the price of the whole booking isn't a whole cent, it is rounded up.
- `find` takes the room with the fewest seats that is free and big enough. Of two with the same seats it's the cheaper one, and then the one that was added first.
- A booking doesn't become cheaper by `move`: if the new time would cost less, the price stays as it was.

Everything else stays as it is today.
