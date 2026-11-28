"""Standard-Dartscheiben-Geometrie (Steeldart, 20 Segmente).

Alle Radien in Millimetern, auf den Mittelpunkt der Scheibe bezogen.
Koordinatensystem: Bildkoordinaten (x nach rechts, y nach unten).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

SECTORS = (20, 1, 18, 4, 13, 6, 10, 15, 2, 17, 3, 19, 7, 16, 8, 11, 14, 9, 12, 5)

R_BULL_INNER = 6.35
R_BULL_OUTER = 15.9
R_TRIPLE_IN = 99.0
R_TRIPLE_OUT = 107.0
R_DOUBLE_IN = 162.0
R_DOUBLE_OUT = 170.0
R_BOARD_EDGE = 225.5

RING_LABELS = ("MISS", "1", "2", "3", "D", "B", "T")


@dataclass(frozen=True)
class Calibration:
    """Abbildung zwischen Bildpixeln und Scheiben-Millimetern."""

    center_x: float
    center_y: float
    scale: float  # Pixel pro Millimeter

    @property
    def center(self) -> tuple[float, float]:
        return (self.center_x, self.center_y)

    def to_board_mm(self, px: float, py: float) -> tuple[float, float]:
        return ((px - self.center_x) / self.scale, (py - self.center_y) / self.scale)

    def to_image_px(self, mx: float, my: float) -> tuple[float, float]:
        return (self.center_x + mx * self.scale, self.center_y + my * self.scale)


@dataclass
class BoardModel:
    sectors: tuple[int, ...] = SECTORS
    r_bull_inner: float = R_BULL_INNER
    r_bull_outer: float = R_BULL_OUTER
    r_triple_in: float = R_TRIPLE_IN
    r_triple_out: float = R_TRIPLE_OUT
    r_double_in: float = R_DOUBLE_IN
    r_double_out: float = R_DOUBLE_OUT
    r_board_edge: float = R_BOARD_EDGE
    numbers: dict[int, str] = field(default_factory=dict)

    def sector_at(self, mx: float, my: float) -> int:
        angle = math.degrees(math.atan2(mx, -my)) % 360.0
        index = int(((angle + 9.0) % 360.0) // 18.0)
        return self.sectors[index]

    def score_at(self, mx: float, my: float) -> tuple[str, int]:
        """Liefert (Ring, Wert) für einen Punkt in Scheibenmillimetern."""
        r = math.hypot(mx, my)
        sector = self.sector_at(mx, my)
        if r <= self.r_bull_inner:
            return ("B", 50)
        if r <= self.r_bull_outer:
            return ("B", 25)
        if r > self.r_board_edge:
            return ("MISS", 0)
        if self.r_double_in <= r <= self.r_double_out:
            return ("D", 2 * sector)
        if self.r_triple_in <= r <= self.r_triple_out:
            return ("T", 3 * sector)
        return ("1", sector)

    def ring_label(self, ring: str, value: int) -> str:
        if ring == "B":
            return "BULL" if value == 50 else "25"
        if ring == "MISS":
            return "MISS"
        if ring == "T":
            return f"T{value // 3}"
        if ring == "D":
            return f"D{value // 2}"
        return str(value)


def make_default_board() -> BoardModel:
    return BoardModel()
