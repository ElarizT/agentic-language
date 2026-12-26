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
    taken: int = 0                  # points taken away from the team

    def add(self, m: Match) -> None:
        shot, got = m.of(self.team)
        self.won += shot > got
        self.drawn += shot == got
        self.lost += shot < got
        self.shot += shot
        self.got += got

    def played(self) -> int:
        return self.won + self.drawn + self.lost

    def points(self) -> int:
        """3 for a win and 1 for a draw."""
        return 3 * self.won + self.drawn - self.taken


@dataclass(frozen=True)
class Place:
    rank: int
    record: Record


def record(team: str, matches: list[Match]) -> Record:
    out = Record(team)
    for m in matches:
        out.add(m)
    return out


def head_to_head(team: str, group: list[str], league: League) -> Record:
    """What a team did in the matches between the teams of its group, the teams with the same points."""
    return record(team, [m for m in league.matches.values()
                         if m.home in group and m.away in group and team in (m.home, m.away)])


def table(league: League) -> list[Place]:
    """The best first. Teams with the same points are compared by their matches against each other first,
    then by the difference of goals and the goals of all matches. Teams that are equal in everything share a place,
    and stand there by their names."""
    recs = {t: record(t, league.played(t)) for t in league.teams}
    for t in league.teams:
        recs[t].taken = league.penalty.get(t, 0)
    groups: dict[int, list[str]] = {}
    for t in league.teams:
        groups.setdefault(recs[t].points(), []).append(t)

    def key(t: str) -> tuple[int, ...]:
        r = recs[t]
        h = head_to_head(t, groups[r.points()], league)
        return (-r.points(), -h.points(), h.got - h.shot, -h.shot, r.got - r.shot, -r.shot)

    ranked = sorted(league.teams, key=lambda t: (key(t), t))
    out: list[Place] = []
    for i, t in enumerate(ranked):
        same = i > 0 and key(ranked[i - 1]) == key(t)
        out.append(Place(out[-1].rank if same else i + 1, recs[t]))
    return out
