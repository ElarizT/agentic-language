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
    penalty: int = 0

    def add(self, m: Match) -> None:
        shot, got = m.of(self.team)
        self.won += shot > got
        self.drawn += shot == got
        self.lost += shot < got
        self.shot += shot
        self.got += got

    def played(self) -> int:
        return self.won + self.drawn + self.lost

    def earned(self) -> int:
        """3 for a win and 1 for a draw."""
        return 3 * self.won + self.drawn

    def points(self) -> int:
        """What the table counts: the points earned, less those taken away."""
        return self.earned() - self.penalty


@dataclass(frozen=True)
class Place:
    rank: int
    record: Record


def record(team: str, matches: list[Match], penalty: int = 0) -> Record:
    out = Record(team, penalty=penalty)
    for m in matches:
        out.add(m)
    return out


def table(league: League) -> list[Place]:
    """The best first. Teams with the same points are first compared by their matches against each other,
    once for all of them; then by the goals of all matches. Teams that are equal in everything share a place,
    and stand there by their names."""
    overall = {t: record(t, league.played(t), league.penalty.get(t, 0)) for t in league.teams}
    same_points: dict[int, list[str]] = {}
    for t in league.teams:
        same_points.setdefault(overall[t].points(), []).append(t)

    def order(t: str) -> tuple[int, ...]:
        r = overall[t]
        group = set(same_points[r.points()])
        among = record(t, [m for m in league.matches.values()
                           if m.home in group and m.away in group and t in (m.home, m.away)])
        return (-r.points(), -among.earned(), among.got - among.shot, r.got - r.shot, -r.shot)

    teams = sorted(league.teams, key=lambda t: (order(t), t))
    out: list[Place] = []
    for i, t in enumerate(teams):
        same = i > 0 and order(teams[i - 1]) == order(t)
        out.append(Place(out[-1].rank if same else i + 1, overall[t]))
    return out
