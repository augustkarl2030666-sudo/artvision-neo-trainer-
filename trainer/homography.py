"""Homographien und perspektivische Bildentzerrung (nur numpy)."""
from __future__ import annotations

import numpy as np
from PIL import Image


def dlt_homography(src: list[tuple[float, float]], dst: list[tuple[float, float]]) -> np.ndarray:
    """Berechnet die 3x3-Homographie mit 4 Punktkorrespondenzen (DLT)."""
    assert len(src) == 4 and len(dst) == 4
    a: list[list[float]] = []
    for (x, y), (u, v) in zip(src, dst):
        a.append([x, y, 1, 0, 0, 0, -u * x, -u * y, -u])
        a.append([0, 0, 0, x, y, 1, -v * x, -v * y, -v])
    _, _, vt = np.linalg.svd(np.asarray(a, dtype=np.float64))
    return vt[-1].reshape(3, 3)


def rect_to_quad(w: float, h: float,
                 quad: list[tuple[float, float]]) -> np.ndarray:
    """Homographie von Bildeckpunkten (0,0),(w,0),(w,h),(0,h) auf ein Viereck."""
    src = [(0.0, 0.0), (float(w), 0.0), (float(w), float(h)), (0.0, float(h))]
    return dlt_homography(src, quad)


def apply(h: np.ndarray, x: float, y: float) -> tuple[float, float]:
    out = h @ np.array([x, y, 1.0], dtype=np.float64)
    return (out[0] / out[2], out[1] / out[2])


def apply_inverse(h: np.ndarray, x: float, y: float) -> tuple[float, float]:
    return apply(np.linalg.inv(h), x, y)


def warp_image(image: Image.Image, h: np.ndarray,
               background: tuple[int, int, int, int] = (110, 110, 114, 255)) -> Image.Image:
    """Entzerrt das Bild mit inverser Abbildung + bilinearer Abtastung."""
    arr = np.asarray(image.convert("RGBA"), dtype=np.float32)
    sh, sw = arr.shape[:2]
    w, hgt = image.size
    ys, xs = np.mgrid[0:hgt, 0:w]
    hinv = np.linalg.inv(h)
    px = hinv[0, 0] * xs + hinv[0, 1] * ys + hinv[0, 2]
    py = hinv[1, 0] * xs + hinv[1, 1] * ys + hinv[1, 2]
    pz = hinv[2, 0] * xs + hinv[2, 1] * ys + hinv[2, 2]
    sx = px / pz
    sy = py / pz
    valid = (sx >= 0) & (sy >= 0) & (sx < sw - 1) & (sy < sh - 1)

    x0 = np.clip(np.floor(sx).astype(np.int32), 0, sw - 2)
    y0 = np.clip(np.floor(sy).astype(np.int32), 0, sh - 2)
    fx = np.clip(sx - x0, 0.0, 1.0)[..., None]
    fy = np.clip(sy - y0, 0.0, 1.0)[..., None]

    top = arr[y0, x0] * (1 - fx) + arr[y0, x0 + 1] * fx
    bottom = arr[y0 + 1, x0] * (1 - fx) + arr[y0 + 1, x0 + 1] * fx
    sampled = top * (1 - fy) + bottom * fy

    out = np.empty((hgt, w, 4), dtype=np.float32)
    out[:] = np.asarray(background, dtype=np.float32)
    out[valid] = sampled[valid]
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGBA")
