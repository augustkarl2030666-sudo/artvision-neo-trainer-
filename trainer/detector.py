"""Automatische Scheiben-Erkennung in Fotos.

Primärpfad: farbbasierte Segmentierung + Kreisfit (numpy/Pillow, immer verfügbar).
Wenn OpenCV installiert ist, wird zusätzlich HoughCircles als Kandidatenquelle
genutzt. Die Erkennung liefert Center + Außenradius; Feinkalibrierung bleibt
manuell in der GUI möglich.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PIL import Image

try:
    import cv2  # type: ignore
    HAS_CV2 = True
except Exception:  # pragma: no cover
    cv2 = None  # type: ignore
    HAS_CV2 = False


@dataclass(frozen=True)
class Detection:
    center: tuple[float, float]
    radius_px: float
    confidence: float
    source: str

    def to_calibration(self, outer_mm: float = 225.5):
        """Der erkannte Radius ist die äußere Scheibenkante (Zahlenring)."""
        from .board import Calibration
        return Calibration(center_x=self.center[0], center_y=self.center[1],
                           scale=self.radius_px / outer_mm)


def _load_array(image: Image.Image) -> np.ndarray:
    return np.asarray(image.convert("RGB"), dtype=np.uint8)


def _color_mask(arr: np.ndarray) -> np.ndarray:
    """Maske typischer Scheibenfarben (grün/rot/creme/schwarz-Segmente)."""
    arr = arr.astype(np.int16)
    r, g, b = arr[..., 0], arr[..., 1], arr[..., 2]
    mx = arr.max(axis=2)
    mn = arr.min(axis=2)
    sat = mx - mn
    green = (g > r + 18) & (g > b + 18) & (sat > 25)
    red = (r > g + 30) & (r > b + 20) & (sat > 40)
    cream = (sat < 45) & (mx > 150) & (r > b + 6)
    dark_thr = float(np.clip(0.35 * np.percentile(mx, 90), 35.0, 150.0))
    dark = mx < dark_thr
    return green | red | cream | dark


def _radial_profile(mask: np.ndarray, cx: float, cy: float, max_r: float,
                    steps: int = 180, stride: int = 2) -> np.ndarray:
    """Flaechengewichtete Maskendichte je Radius-Bin; stride ermoeglicht
    schnelles Scoring ohne die Praezision der Kantennormierung zu verlieren."""
    h, w = mask.shape
    rows = np.arange(0, h, stride, dtype=np.float64)
    cols = np.arange(0, w, stride, dtype=np.float64)
    dist = np.hypot(cols[None, :] - cx, rows[:, None] - cy)
    valid = dist <= max_r
    bins = (dist[valid] / max(max_r, 1.0) * steps).astype(np.int32)
    mv = mask[::stride, ::stride][valid]
    prof = np.bincount(bins, weights=mv.astype(np.float64), minlength=steps)
    counts = np.bincount(bins, minlength=steps).clip(1)
    return prof / counts


def _circle_score(mask: np.ndarray, cx: float, cy: float, radius: float,
                  stride: int = 1) -> float:
    """Bewertet, wie scharf die Maskengrenze am Ring radius liegt."""
    prof = _radial_profile(mask, cx, cy, radius * 1.15, steps=90, stride=stride)
    inside = prof[: int(90 * 0.87)].mean()
    outside = prof[int(90 * 0.93):].mean()
    return float(inside - outside)


def detect_board(image: Image.Image) -> Detection | None:
    arr = _load_array(image)
    mask = _color_mask(arr)
    h, w = mask.shape
    candidates: list[tuple[float, float, float]] = []

    if HAS_CV2:
        small = cv2.resize(arr, (w // 2, h // 2))
        gray = cv2.cvtColor(small, cv2.COLOR_RGB2GRAY)
        gray = cv2.medianBlur(gray, 5)
        circles = cv2.HoughCircles(gray, cv2.HOUGH_GRADIENT, dp=1.2,
                                   minDist=min(w, h) // 2,
                                   param1=110, param2=60,
                                   minRadius=min(w, h) // 8,
                                   maxRadius=min(w, h) // 2)
        if circles is not None:
            for cx, cy, r in circles[0][:5]:
                candidates.append((cx * 2.0, cy * 2.0, r * 2.0))

    ys, xs = np.nonzero(mask)
    if len(xs) < 100:
        return None
    candidates.append((float(xs.mean()), float(ys.mean()), 0.0))

    best: Detection | None = None
    best_score = -1e9
    max_dim = float(max(w, h))
    for cx, cy, r0 in candidates:
        dmax = min(cx, cy, w - cx, h - cy, max_dim / 2)
        if dmax < 10:
            continue
        radii = np.linspace(max(12.0, r0 * 0.4), dmax * 0.98, 48)
        for r in radii:
            score = _circle_score(mask, cx, cy, float(r), stride=2)
            if score > best_score:
                best_score = score
                best = Detection(center=(cx, cy), radius_px=float(r),
                                 confidence=max(0.0, min(1.0, score * 4)),
                                 source="cv2+hough" if (HAS_CV2 and r0 > 0) else "colorfit")
    if best is None or best.radius_px < 12:
        return None

    best = _refine_radius(mask, best)
    shift_x = _refine_center(mask, best, axis=0)
    shift_y = _refine_center(mask, best, axis=1)
    center = (best.center[0] + shift_x, best.center[1] + shift_y)
    best = Detection(center=center, radius_px=best.radius_px,
                     confidence=best.confidence, source=best.source)

    edge_r = _measure_edge_radius(mask, center, best.radius_px)
    if edge_r is not None and abs(edge_r - best.radius_px) < best.radius_px * 0.10:
        best = Detection(center=center, radius_px=edge_r,
                         confidence=best.confidence, source=best.source)
    return best


def _measure_edge_radius(mask: np.ndarray, center: tuple[float, float],
                         r0: float) -> float | None:
    """Misst die äußere Maskenkante: äußerster Radius der kontiguieren
    Maskenregion, die das Scheibeninnere enthält (robust gegen Drähte,
    die als Kerben im Dichteprofil erscheinen)."""
    steps = 600
    prof = _radial_profile(mask, center[0], center[1], r0 * 1.15, steps=steps,
                           stride=1)
    edges = np.linspace(0.0, r0 * 1.15, steps + 1)
    mid = (edges[:-1] + edges[1:]) / 2.0
    above = prof > 0.5
    idx = int(np.searchsorted(mid, r0 * 0.5))
    if idx >= len(above) or not above[idx]:
        return None
    hi = idx
    while hi + 1 < len(above) and above[hi + 1]:
        hi += 1
    return float(mid[hi])


def _refine_radius(mask: np.ndarray, det: Detection, span_frac: float = 0.03) -> Detection:
    span = det.radius_px * span_frac
    best_r, best_score = det.radius_px, -1e9
    for r in np.linspace(det.radius_px - span, det.radius_px + span, 25):
        s = _circle_score(mask, det.center[0], det.center[1], float(r))
        if s > best_score:
            best_score, best_r = s, float(r)
    return Detection(center=det.center, radius_px=best_r,
                     confidence=det.confidence, source=det.source)


def _refine_center(mask: np.ndarray, det: Detection, axis: int, span_frac: float = 0.06) -> float:
    cx, cy = det.center
    span = det.radius_px * span_frac
    best_shift, best_score = 0.0, -1e9
    for shift in np.linspace(-span, span, 13):
        c = (cx + (shift if axis == 0 else 0.0), cy + (shift if axis == 1 else 0.0))
        s = _circle_score(mask, c[0], c[1], det.radius_px)
        if s > best_score:
            best_score, best_shift = s, float(shift)
    return best_shift


def detect_from_file(path: str) -> Detection | None:
    return detect_board(Image.open(path))


def predict_point(png_bytes: bytes, label: dict, board, use_homography: bool = False) -> dict | None:
    """Wertet einen Sollpunkt im Frame mit Detector-Kalibrierung aus.

    use_homography=True nutzt die im Label gespeicherte Homographie
    (Perspektiv-Obergrenze); sonst affiner Detector-Pfad.
    """
    import io

    import numpy as np

    from .board import Calibration
    from .homography import apply_inverse

    img = Image.open(io.BytesIO(png_bytes)).convert("RGB")
    det = detect_board(img)
    if det is None:
        return None
    point = label["point"]
    x, y = point["x_px"], point["y_px"]
    hom = label.get("homography") if use_homography else None
    if hom:
        h = np.asarray(hom, dtype=np.float64).reshape(3, 3)
        bx, by = apply_inverse(h, x, y)
        cal = label["calibration"]
        calib = Calibration(cal["center_x"], cal["center_y"], cal["scale"])
    else:
        calib = det.to_calibration()
        bx, by = x, y
    mx = (bx - calib.center_x) / calib.scale
    my = (by - calib.center_y) / calib.scale
    ring, value = board.score_at(mx, my)
    return {"ring": ring, "value": value}
