"""The table: who is where, and why."""
from dataclasses import dataclass

from league import League, Match


@dataclass
class Record:
    """What a team has done in some matches."""
    team: str
    won: int = 0
    drawn: int = 0
    lost: int = 0
    shot: int = 0
    got: int = 0
    adjust: int = 0             # points taken away from the team

    def add(self, m: Match) -> None:
        shot, got = m.of(self.team)
        self.won += shot > got
        self.drawn += shot == got
        self.lost += shot < got
        self.shot += shot
        self.got += got

    def played(self) -> int:
        return self.won + self.drawn + self.lost

    def match_points(self) -> int:
        """3 for a win and 1 for a draw."""
        return 3 * self.won + self.drawn

    def points(self) -> int:
        """The points of the table: the match points, less those taken away."""
        return self.match_points() + self.adjust


@dataclass(frozen=True)
class Place:
    rank: int
    record: Record


def record(team: str, matches: list[Match], adjust: int = 0) -> Record:
    out = Record(team, adjust=adjust)
    for m in matches:
        out.add(m)
    return out


def table(league: League) -> list[Place]:
    """The best first. More points first; then, among teams with the same points only, their matches against each
    other (points, then difference of goals); then the difference of goals and the goals of all matches.
    Teams that are equal in everything share a place, and stand there by their names."""
    records = {t: record(t, league.played(t), league.minus.get(t, 0)) for t in league.teams}
    group: dict[int, set[str]] = {}          # the teams with the same points
    for t in league.teams:
        group.setdefault(records[t].points(), set()).add(t)

    def key(t: str) -> tuple[int, ...]:
        r = records[t]
        members = group[r.points()]
        among = [m for m in league.matches.values() if m.home in members and m.away in members]
        mine = record(t, [m for m in among if t in (m.home, m.away)])
        return (-r.points(), -mine.match_points(), mine.got - mine.shot, r.got - r.shot, -r.shot)

    ordered = sorted(league.teams, key=lambda t: (key(t), t))
    keys = [key(t) for t in ordered]
    out: list[Place] = []
    for i, t in enumerate(ordered):
        same = i > 0 and keys[i - 1] == keys[i]
        out.append(Place(out[-1].rank if same else i + 1, records[t]))
    return out
