"""Synthetischer Scheiben-Renderer (PIL) für Trainingsframes und Visualisierung."""
from __future__ import annotations

import math

from PIL import Image, ImageDraw, ImageFont

from .board import BoardModel

COLOR_DARK = (16, 18, 20, 255)
COLOR_LIGHT = (238, 232, 213, 255)
COLOR_RED = (196, 30, 40, 255)
COLOR_GREEN = (20, 120, 60, 255)
COLOR_WIRE = (180, 186, 192, 255)
COLOR_NUMBERS = (238, 232, 213, 255)


def render_board(board: BoardModel | None = None, size: int = 1000) -> Image.Image:
    board = board or BoardModel()
    img = Image.new("RGBA", (size, size), (110, 110, 114, 255))
    draw = ImageDraw.Draw(img)
    c = size / 2.0
    s = (size / 2.0 - size * 0.08) / board.r_board_edge  # px pro mm

    def circle(r_mm, fill, outline=None):
        rp = r_mm * s
        draw.ellipse([c - rp, c - rp, c + rp, c + rp], fill=fill, outline=outline)

    circle(board.r_board_edge, (30, 30, 32, 255))

    for i, number in enumerate(board.sectors):
        a0 = math.radians(i * 18 - 9)
        a1 = math.radians(i * 18 + 9)
        dark = i % 2 == 0
        _pie(draw, c, board.r_bull_outer * s, board.r_triple_in * s, a0, a1,
             COLOR_DARK if dark else COLOR_LIGHT)
        _pie(draw, c, board.r_triple_in * s, board.r_triple_out * s, a0, a1,
             COLOR_RED if dark else COLOR_GREEN)
        _pie(draw, c, board.r_triple_out * s, board.r_double_in * s, a0, a1,
             COLOR_DARK if dark else COLOR_LIGHT)
        _pie(draw, c, board.r_double_in * s, board.r_double_out * s, a0, a1,
             COLOR_RED if dark else COLOR_GREEN)
        _pie(draw, c, board.r_double_out * s, board.r_board_edge * s, a0, a1,
             COLOR_DARK if dark else COLOR_LIGHT)
        _number(draw, c, s, board.r_board_edge - 27, a0, a1, number)

    circle(board.r_bull_outer, COLOR_GREEN, outline=COLOR_WIRE)
    circle(board.r_bull_inner, COLOR_RED, outline=COLOR_WIRE)
    return img


def _pie(draw, c, r_in, r_out, a0, a1, fill):
    # PIL misst Winkel ab 3 Uhr im Uhrzeigersinn; Modellwinkel 0 = 12 Uhr.
    draw.pieslice([c - r_out, c - r_out, c + r_out, c + r_out],
                  math.degrees(a0) - 90.0, math.degrees(a1) - 90.0, fill=fill)
    rp = r_in
    draw.pieslice([c - rp, c - rp, c + rp, c + rp], 0, 360, fill=(0, 0, 0, 0))


def _number(draw, c, s, r_mm, a0, a1, number):
    r = r_mm * s
    am = (a0 + a1) / 2
    x = c + r * math.sin(am)
    y = c - r * math.cos(am)
    font = _font(int(max(10, s * 9)))
    text = str(number)
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.text((x - tw / 2, y - th / 2 - bbox[1]), text, font=font, fill=COLOR_NUMBERS)


_FONT_CACHE: dict[int, object] = {}


def _font(size: int):
    if size in _FONT_CACHE:
        return _FONT_CACHE[size]
    font = None
    for name in ("arial.ttf", "DejaVuSans.ttf", "segoeui.ttf",
                 "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        try:
            font = ImageFont.truetype(name, size)
            break
        except Exception:
            continue
    if font is None:
        font = ImageFont.load_default(size=size)
    _FONT_CACHE[size] = font
    return font


def draw_hit(img: Image.Image, calib, mx: float, my: float, color=(255, 210, 0, 255),
             radius_mm: float = 5.0, label: str | None = None,
             label_size: int | None = None) -> Image.Image:
    img = img.convert("RGBA")
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    px, py = calib.to_image_px(mx, my)
    r = radius_mm * calib.scale
    d.ellipse([px - r, py - r, px + r, py + r], fill=color, outline=(0, 0, 0, 255))
    if label:
        font = _font(int(label_size if label_size else max(10, r * 1.6)))
        d.text((px + r, py - r), label, font=font, fill=(255, 255, 255, 255))
    return Image.alpha_composite(img, overlay).convert("RGBA")
