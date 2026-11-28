"""Hintergrund-Transparenz: Freistellen der Scheibe per Flood-Fill ab den
Bildrändern (Farbtoleranz).

Ergebnis: RGBA-PNG, Scheibe deckend, Hintergrund transparent.
"""
from __future__ import annotations

import numpy as np
from PIL import Image


def make_background_transparent(image: Image.Image, tolerance: int = 28,
                                feather: int = 2) -> Image.Image:
    rgba = image.convert("RGBA")
    arr = np.asarray(rgba).astype(np.int16)
    rgb = arr[..., :3]

    bg = _sample_border_color(rgb)
    dist = np.abs(rgb - bg[None, None, :]).sum(axis=2)
    similar = dist <= tolerance * 3

    background = _flood_from_borders(similar)
    alpha = np.where(background, 0, 255).astype(np.uint8)

    if feather > 0:
        alpha = _box_blur(alpha, feather)
        core = ~_dilate(background, feather + 2)
        alpha = np.where(core, 255, alpha)

    arr[..., 3] = alpha
    return Image.fromarray(arr.astype(np.uint8), "RGBA")


def _sample_border_color(rgb: np.ndarray) -> np.ndarray:
    border = np.concatenate([
        rgb[0, :, :], rgb[-1, :, :], rgb[:, 0, :], rgb[:, -1, :]
    ], axis=0)
    return border.mean(axis=0)


def _flood_from_borders(similar: np.ndarray) -> np.ndarray:
    h, w = similar.shape
    visited = np.zeros((h, w), dtype=bool)
    stack: list[tuple[int, int]] = []
    for x in range(w):
        for y in (0, h - 1):
            if similar[y, x] and not visited[y, x]:
                visited[y, x] = True
                stack.append((y, x))
    for y in range(h):
        for x in (0, w - 1):
            if similar[y, x] and not visited[y, x]:
                visited[y, x] = True
                stack.append((y, x))
    while stack:
        y, x = stack.pop()
        for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
            if 0 <= ny < h and 0 <= nx < w and similar[ny, nx] and not visited[ny, nx]:
                visited[ny, nx] = True
                stack.append((ny, nx))
    return visited


def _dilate(mask: np.ndarray, k: int) -> np.ndarray:
    out = mask.copy()
    for dy in range(-k, k + 1):
        for dx in range(-k, k + 1):
            out |= np.roll(np.roll(mask, dy, axis=0), dx, axis=1)
    return out


def _box_blur(alpha: np.ndarray, k: int) -> np.ndarray:
    a = alpha.astype(np.float32)
    acc = np.zeros_like(a)
    for dy in range(-k, k + 1):
        for dx in range(-k, k + 1):
            acc += np.roll(np.roll(a, dy, axis=0), dx, axis=1)
    return np.clip(acc / ((2 * k + 1) ** 2), 0, 255).astype(np.uint8)
