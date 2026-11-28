"""Wurf- und Partie-Simulation mit Streumodell und Statistik."""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

from .board import BoardModel, Calibration
from .scoring import BaseGame, Throw, X01Game, create_game


@dataclass
class PlayerProfile:
    name: str
    aim: tuple[float, float] = (0.0, -110.0)  # Ziel in Scheiben-mm (T20-Standard)
    sigma_mm: float = 18.0                    # Streuung
    sigma_ring: float = 8.0                   # zusätzliche Radialstreuung


def sample_throw(profile: PlayerProfile, rng: random.Random,
                 target_mm: tuple[float, float] | None = None) -> tuple[float, float]:
    aim = target_mm if target_mm is not None else profile.aim
    if hasattr(rng, "gauss"):
        mx = rng.gauss(aim[0], profile.sigma_mm)
        my = rng.gauss(aim[1], profile.sigma_mm)
    else:
        mx = float(rng.normal(aim[0], profile.sigma_mm))
        my = float(rng.normal(aim[1], profile.sigma_mm))
    radial = math.hypot(mx, my)
    if radial > 0 and profile.sigma_ring > 0:
        push = rng.gauss(0.0, profile.sigma_ring) if hasattr(rng, "gauss") \
            else float(rng.normal(0.0, profile.sigma_ring))
        factor = max(0.0, 1.0 + push / radial)
        mx, my = mx * factor, my * factor
    return (mx, my)


def aim_point(board: BoardModel, ring: str, value: int) -> tuple[float, float]:
    """Zielpunkt (mm) für ein Feld wie D16, T20, 5, BULL."""
    if ring == "B":
        return (0.0, 0.0)
    sector = value if ring == "1" else value // (3 if ring == "T" else 2)
    if sector not in board.sectors:
        raise ValueError(f"Ungueltiges Zielfeld: {ring}{value}")
    idx = board.sectors.index(sector)
    angle = math.radians(idx * 18)
    radius = {"T": (board.r_triple_in + board.r_triple_out) / 2,
              "D": (board.r_double_in + board.r_double_out) / 2,
              "1": (board.r_bull_outer + board.r_triple_in) / 2}[ring]
    return (radius * math.sin(angle), -radius * math.cos(angle))


def _aim_for(game: BaseGame, board: BoardModel) -> tuple[float, float] | None:
    player = game.current_player()
    if isinstance(game, X01Game):
        remaining = player.score
        if remaining == 50:
            return aim_point(board, "B", 50)
        if 2 <= remaining <= 40 and remaining % 2 == 0:
            return aim_point(board, "D", remaining)
        if 3 <= remaining <= 60 and remaining % 3 == 0:
            return aim_point(board, "T", remaining)
        if 2 <= remaining <= 40 and (remaining - 2) in board.sectors:
            return aim_point(board, "1", remaining - 2)
        return aim_point(board, "T", 20)
    mode = game.mode
    if mode == "Around the Clock":
        target = player.extra.get("target", 1)
        if 1 <= target <= 20:
            return aim_point(board, "1", target)
        return None
    if mode == "Shanghai":
        rnd = player.extra.get("round", 1)
        if 1 <= rnd <= 7:
            return aim_point(board, "T", rnd * 3) if rnd * 3 <= 60 else aim_point(board, "1", rnd)
        return None
    if mode == "Cricket":
        marks = player.extra.get("marks", {})
        for number in (20, 19, 18, 17, 16, 15, 25):
            if marks.get(number, 0) < 3:
                return aim_point(board, "B", 50) if number == 25 else aim_point(board, "T", number * 3)
        return None
    if mode == "Halve It":
        idx = player.extra.get("target_idx", 0)
        from .scoring import HALVE_IT_TARGETS
        target_val = HALVE_IT_TARGETS[idx % len(HALVE_IT_TARGETS)]
        if target_val == "B":
            return aim_point(board, "B", 50)
        if target_val == 25:
            return aim_point(board, "B", 25)
        return aim_point(board, "1", int(target_val))
    return None


@dataclass
class SimDart:
    player: str
    mm: tuple[float, float]
    throw: Throw


@dataclass
class MatchResult:
    mode: str
    winner: str | None
    darts: list[SimDart] = field(default_factory=list)
    turns: int = 0
    stats: dict = field(default_factory=dict)


def simulate_match(mode: str, profiles: list[PlayerProfile], board: BoardModel | None = None,
                   options: dict | None = None, seed: int | None = None,
                   max_turns: int = 4000) -> MatchResult:
    board = board or BoardModel()
    rng = random.Random(seed)
    game: BaseGame = create_game(mode, [p.name for p in profiles], options)
    result = MatchResult(mode=mode, winner=None)
    while not game.finished and result.turns < max_turns:
        result.turns += 1
        profile = profiles[game.turn % len(profiles)]
        for _ in range(3):
            if game.finished:
                break
            mm = sample_throw(profile, rng, _aim_for(game, board))
            ring, value = board.score_at(*mm)
            events = game.throw(Throw(ring, value))
            result.darts.append(SimDart(events.player, mm, Throw(ring, value)))
            if events.won:
                result.winner = events.player
                break
    result.stats = compute_stats(game, result.darts)
    return result


def compute_stats(game: BaseGame, darts: list[SimDart]) -> dict:
    by_player: dict[str, list[SimDart]] = {}
    for d in darts:
        by_player.setdefault(d.player, []).append(d)
    stats = {}
    for p in game.players:
        pd = by_player.get(p.name, [])
        total = sum(d.throw.points for d in pd)
        first9 = sum(d.throw.points for d in pd[:9])
        doubles = [d for d in pd if d.throw.ring == "D"]
        stats[p.name] = {
            "darts": len(pd),
            "punkte": total,
            "three_dart_avg": round(total / (len(pd) / 3.0), 2) if pd else 0.0,
            "first9_avg": round(first9 / 3.0, 2) if len(pd) >= 3 else 0.0,
            "doubles_thrown": len(doubles),
        }
    return stats


def heatmap(darts: list[SimDart], board: BoardModel, calib: Calibration, size: int = 480):
    """Erzeugt ein RGBA-Heatmap-Overlay (PIL) der Trefferpunkte."""
    from PIL import Image, ImageDraw

    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    r_edge_px = board.r_board_edge * calib.scale
    cx = size / 2
    grid = max(1, int(r_edge_px // 4))
    cells: dict[tuple[int, int], int] = {}
    for d in darts:
        px, py = calib.to_image_px(*d.mm)
        key = (int((px - cx + r_edge_px) // grid), int((py - cx + r_edge_px) // grid))
        cells[key] = cells.get(key, 0) + 1
    if cells:
        peak = max(cells.values())
        for (gx, gy), n in cells.items():
            x0 = cx - r_edge_px + gx * grid
            y0 = cx - r_edge_px + gy * grid
            alpha = int(20 + 200 * (n / peak))
            draw.ellipse([x0, y0, x0 + grid, y0 + grid], fill=(255, 40, 40, alpha))
    return img
