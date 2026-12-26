The program in the current directory keeps the table of a league. It reads commands from standard input, one per line, and answers each. `command` takes a line apart, `league` holds the teams and matches, `table` works out the table, `report` answers questions, and `main` reads the input. The tests in `tests/` show what it does today.

The rules of the league change:

- If teams have the same number of points, their matches against each other count first. For all teams with this number of points, take only the matches between them: more points in these matches are better, and then the higher difference of goals in these matches. If teams are still equal, it goes on as today, with the difference of goals and the goals of all matches. The comparison is made once for all teams with the same points, and isn't started again for a part of them.
- A `result` for a match that has been played already corrects it, and the answer is `corrected`. The match keeps its place among the others: it isn't the newest one now.
- `minus TEAM N` takes N points away from a team, a number from 1 to 99, and answers `ok`. Several of them add up, and a team can have less than 0 points. The points of a team are then lower everywhere, but not in the comparison of matches against each other, which has nothing to do with them.
- `leader` is about points alone: it names all teams that have the most points, in the order of the table. If it's only one, the answer says as today how many points it is ahead of the team with the next most.

Everything else stays as it is today.
