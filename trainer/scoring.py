"""Regel-Engine für die Simulation: X01, Count-Up, Around the Clock,
Cricket, Shanghai, Halve It.

Bewertungen erfolgen ausschließlich über (ring, value)-Paare der
Scheibengeometrie; kein Zugriff auf Bilder.
"""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Callable


GAME_MODES = ("501", "301", "701", "Count-Up", "Around the Clock",
              "Cricket", "Shanghai", "Halve It")


@dataclass(frozen=True)
class Throw:
    ring: str      # "1", "D", "T", "B", "MISS"
    value: int     # Punktwert (0 bei MISS)

    @property
    def points(self) -> int:
        return self.value


@dataclass
class PlayerState:
    name: str
    score: int = 0
    extra: dict = field(default_factory=dict)


@dataclass
class TurnEvents:
    player: str
    darts: list[Throw] = field(default_factory=list)
    scored: int = 0
    busted: bool = False
    won: bool = False


class BaseGame:
    mode = "?"

    def __init__(self, players: list[str], options: dict | None = None):
        if not 1 <= len(players) <= 8:
            raise ValueError("1 bis 8 Spieler erlaubt")
        self.players = [PlayerState(n) for n in players]
        self.options = dict(options or {})
        self.turn = 0
        self.darts_in_turn = 0
        self.finished = False
        self.history: list[dict] = []
        self.game_id = str(uuid.uuid4())
        self.started_at = time.time()

    def current_player(self) -> PlayerState:
        return self.players[self.turn % len(self.players)]

    def _end_turn(self, events: TurnEvents, undo_snapshot: dict | None = None) -> None:
        self.history.append({
            "player": events.player,
            "darts": [(t.ring, t.value) for t in events.darts],
            "scored": events.scored,
            "busted": events.busted,
            "undo": undo_snapshot,
        })
        if events.won:
            self.finished = True
            return
        self.darts_in_turn = 0
        self.turn += 1

    def throw(self, throw: Throw) -> TurnEvents:  # pragma: no cover - override
        raise NotImplementedError

    def undo(self) -> bool:
        if not self.history:
            return False
        entry = self.history.pop()
        snap = entry.get("undo")
        if snap is not None:
            self._restore(snap)
        return True

    def _snapshot(self) -> dict:
        return {
            "turn": self.turn,
            "darts_in_turn": self.darts_in_turn,
            "players": [(p.name, p.score, dict(p.extra)) for p in self.players],
            "finished": self.finished,
        }

    def _restore(self, snap: dict) -> None:
        self.turn = snap["turn"]
        self.darts_in_turn = snap["darts_in_turn"]
        self.finished = snap["finished"]
        for player, (name, score, extra) in zip(self.players, snap["players"]):
            player.name, player.score, player.extra = name, score, dict(extra)


class X01Game(BaseGame):
    """501/301/701; Optionen: double_in, double_out, target."""

    def __init__(self, players, options=None):
        opts = {"double_in": False, "double_out": True}
        opts.update(options or {})
        super().__init__(players, opts)
        target = int(self.options.get("target", 0)) or int(self.mode if self.mode.isdigit() else 501)
        self.target = target
        for p in self.players:
            p.score = target

    def throw(self, throw: Throw) -> TurnEvents:
        events = TurnEvents(player=self.current_player().name)
        p = self.current_player()
        snap = self._snapshot()
        if self.darts_in_turn == 0:
            self._turn_start = self._snapshot()

        if self.options["double_in"] and not p.extra.get("started"):
            if throw.ring != "D":
                events.darts.append(throw)
                self.darts_in_turn += 1
                if self.darts_in_turn >= 3:
                    self._end_turn(events, snap)
                return events
            p.extra["started"] = True

        remaining = p.score - throw.points
        events.darts.append(throw)
        self.darts_in_turn += 1

        if remaining < 0 or (remaining == 1 and self.options["double_out"]):
            events.busted = True
            p.score = self._turn_start["players"][self.turn % len(self.players)][1]
            self._end_turn(events, snap)
            return events
        if remaining == 0:
            if self.options["double_out"] and throw.ring != "D" and throw.ring != "B":
                events.busted = True
                p.score = snap["players"][self.turn % len(self.players)][1]
                self._end_turn(events, snap)
                return events
            p.score = 0
            events.scored = snap["players"][self.turn % len(self.players)][1]
            events.won = True
            self._end_turn(events, snap)
            return events

        p.score = remaining
        events.scored = throw.points
        if self.darts_in_turn >= 3:
            self._end_turn(events, snap)
        return events


class CountUpGame(BaseGame):
    mode = "Count-Up"

    def __init__(self, players, options=None):
        opts = {"target": 1000}
        opts.update(options or {})
        super().__init__(players, opts)

    def throw(self, throw: Throw) -> TurnEvents:
        events = TurnEvents(player=self.current_player().name)
        p = self.current_player()
        snap = self._snapshot()
        events.darts.append(throw)
        self.darts_in_turn += 1
        p.score += throw.points
        events.scored = throw.points
        if p.score >= self.options["target"]:
            events.won = True
        if events.won or self.darts_in_turn >= 3:
            self._end_turn(events, snap)
        return events


class AroundTheClockGame(BaseGame):
    mode = "Around the Clock"

    def __init__(self, players, options=None):
        super().__init__(players, options)
        for p in self.players:
            p.extra["target"] = 1

    def throw(self, throw: Throw) -> TurnEvents:
        events = TurnEvents(player=self.current_player().name)
        p = self.current_player()
        snap = self._snapshot()
        events.darts.append(throw)
        self.darts_in_turn += 1
        target = p.extra["target"]
        hit = _atc_hit(throw, target)
        if hit:
            p.extra["target"] = target + 1
            events.scored = 1
        if p.extra["target"] > 20:
            events.won = True
        if events.won or self.darts_in_turn >= 3:
            self._end_turn(events, snap)
        return events


CRICKET_NUMBERS = (20, 19, 18, 17, 16, 15, 25)


class CricketGame(BaseGame):
    mode = "Cricket"

    def __init__(self, players, options=None):
        super().__init__(players, options)
        for p in self.players:
            p.extra["marks"] = {n: 0 for n in CRICKET_NUMBERS}

    def throw(self, throw: Throw) -> TurnEvents:
        events = TurnEvents(player=self.current_player().name)
        p = self.current_player()
        snap = self._snapshot()
        events.darts.append(throw)
        self.darts_in_turn += 1
        number = _cricket_number(throw)
        if number is not None:
            marks = p.extra["marks"]
            marks[number] = min(3, marks[number] + _cricket_marks(throw))
            opponents_open = any(o.extra["marks"][number] < 3 for o in self.players if o is not p)
            if marks[number] >= 3 and (opponents_open or number == 25):
                if number == 25:
                    events.scored += 25
                else:
                    events.scored += number
            p.score += events.scored
        if all(m >= 3 for m in p.extra["marks"].values()) and \
           all(p.score >= o.score for o in self.players if o is not p):
            events.won = True
        if events.won or self.darts_in_turn >= 3:
            self._end_turn(events, snap)
        return events


def _cricket_number(throw: Throw) -> int | None:
    if throw.ring == "B":
        return 25
    for n in CRICKET_NUMBERS[:-1]:
        if throw.points == n or throw.points == 2 * n or throw.points == 3 * n:
            return n
    return None


def _cricket_marks(throw: Throw) -> int:
    if throw.ring == "B":
        return 2 if throw.value == 50 else 1
    n = throw.points
    if throw.ring == "T":
        return 3
    if throw.ring == "D":
        return 2
    return 1 if n in CRICKET_NUMBERS[:-1] else 0


class ShanghaiGame(BaseGame):
    """7 Runden; in Runde r zählt Zahl r (S/D/T); Shanghai (S+D+T) gewinnt sofort."""

    mode = "Shanghai"

    def __init__(self, players, options=None):
        super().__init__(players, options)
        for p in self.players:
            p.extra["round"] = 1

    def throw(self, throw: Throw) -> TurnEvents:
        events = TurnEvents(player=self.current_player().name)
        p = self.current_player()
        snap = self._snapshot()
        events.darts.append(throw)
        self.darts_in_turn += 1
        rnd = p.extra["round"]
        if _ring_hits_number(throw, rnd):
            p.score += rnd
            events.scored += rnd
            p.extra.setdefault("round_hits", []).append(throw.ring)
        if p.extra.get("round_hits") == ["1", "D", "T"] or \
           {r for r in p.extra.get("round_hits", [])} == {"1", "D", "T"}:
            events.won = True
        if events.won:
            self._end_turn(events, snap)
            return events
        if self.darts_in_turn >= 3:
            p.extra["round"] = rnd + 1
            p.extra["round_hits"] = []
            if p.extra["round"] > 7:
                events.won = p.score == max(o.score for o in self.players)
        if events.won or self.darts_in_turn >= 3:
            self._end_turn(events, snap)
        return events


HALVE_IT_TARGETS = (20, 19, 18, 17, 16, 15, "B", 25)


class HalveItGame(BaseGame):
    mode = "Halve It"

    def throw(self, throw: Throw) -> TurnEvents:
        events = TurnEvents(player=self.current_player().name)
        p = self.current_player()
        snap = self._snapshot()
        events.darts.append(throw)
        self.darts_in_turn += 1
        target = p.extra.get("target_idx", 0)
        target_val = HALVE_IT_TARGETS[target % len(HALVE_IT_TARGETS)]
        if target_val == "B":
            hit = throw.ring == "B"
        elif target_val == 25:
            hit = throw.ring == "B" and throw.value == 25
        else:
            hit = _ring_hits_number(throw, target_val)
        if hit:
            p.score += _halve_value(target_val)
        elif p.score > 0:
            p.score = p.score // 2
            events.busted = True
        if self.darts_in_turn >= 3:
            p.extra["target_idx"] = target + 1
            if p.extra["target_idx"] >= len(HALVE_IT_TARGETS):
                events.won = p.score == max(o.score for o in self.players)
            self.darts_in_turn = 0
            self._end_turn(events, snap)
        return events


def _halve_value(target_val) -> int:
    return 25 if target_val == "B" else int(target_val)


def _ring_hits_number(throw: Throw, number: int) -> bool:
    if throw.ring == "B":
        return number == 25 and throw.value == 25
    sector = {"1": throw.value, "T": throw.value // 3,
              "D": throw.value // 2}.get(throw.ring)
    return sector == number


def _atc_hit(throw: Throw, target: int) -> bool:
    if target == 25:
        return throw.ring == "B"
    return _ring_hits_number(throw, target)


GAME_FACTORY: dict[str, Callable[[list[str], dict | None], BaseGame]] = {
    "501": lambda p, o: X01Game(p, {"target": 501, **(o or {})}),
    "301": lambda p, o: X01Game(p, {"target": 301, **(o or {})}),
    "701": lambda p, o: X01Game(p, {"target": 701, **(o or {})}),
    "Count-Up": lambda p, o: CountUpGame(p, o),
    "Around the Clock": lambda p, o: AroundTheClockGame(p, o),
    "Cricket": lambda p, o: CricketGame(p, o),
    "Shanghai": lambda p, o: ShanghaiGame(p, o),
    "Halve It": lambda p, o: HalveItGame(p, o),
}


def create_game(mode: str, players: list[str], options: dict | None = None) -> BaseGame:
    if mode not in GAME_FACTORY:
        raise ValueError(f"Unbekannter Modus: {mode}")
    game = GAME_FACTORY[mode](players, options)
    game.mode = mode
    return game
