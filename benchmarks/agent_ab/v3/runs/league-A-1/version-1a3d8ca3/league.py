"""The teams and their matches."""
from dataclasses import dataclass

from command import Command, Refused, number, score


@dataclass(frozen=True)
class Match:
    home: str
    away: str
    goals: tuple[int, int]          # home, away

    def of(self, team: str) -> tuple[int, int]:
        """The goals that a team shot, and those that it got."""
        return self.goals if team == self.home else (self.goals[1], self.goals[0])


class League:
    def __init__(self) -> None:
        self.teams: list[str] = []
        self.matches: dict[tuple[str, str], Match] = {}     # by home and away team, in the order in which they were played
        self.minus: dict[str, int] = {}                     # points taken away from each team

    def team(self, name: str) -> str:
        if name not in self.teams:
            raise Refused("team")
        return name

    def match(self, home: str, away: str) -> Match:
        if (self.team(home), self.team(away)) not in self.matches:
            raise Refused("match")
        return self.matches[home, away]

    def penalty(self, team: str) -> int:
        return self.minus.get(team, 0)

    def played(self, team: str) -> list[Match]:
        return [m for m in self.matches.values() if team in (m.home, m.away)]

    def apply(self, c: Command) -> str:
        """Carry out a command that changes something, and return the answer."""
        if c.verb == "team":
            if c.words[0] in self.teams:
                raise Refused("exists")
            self.teams.append(c.words[0])
        elif c.verb == "result":
            goals = score(c.words[2])
            home, away = self.team(c.words[0]), self.team(c.words[1])
            if home == away:
                raise Refused("same")
            fixed = (home, away) in self.matches     # a correction keeps the place of the match
            self.matches[home, away] = Match(home, away, goals)
            return "corrected" if fixed else "ok"
        elif c.verb == "minus":
            n = number(c.words[1], 1)
            team = self.team(c.words[0])
            self.minus[team] = self.minus.get(team, 0) + n
        else:
            m = self.match(c.words[0], c.words[1])
            del self.matches[m.home, m.away]
        return "ok"
