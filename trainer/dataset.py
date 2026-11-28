"""Trainingsdatensätze: synthetische Frames mit Soll-Labels, SHA-Bindung und Export.

Jeder Frame (PNG) wird von einer label.json begleitet, die die SHA-256 des
Bildes und aller Sollpunkte bindet. Leakage-frei: Bildbytes und Labelbytes
werden getrennt gehasht und im Manifest referenziert.
"""
from __future__ import annotations

import hashlib
import io
import json
import math
import random
import zipfile
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from .board import BoardModel, Calibration
from .homography import apply as happly, rect_to_quad, warp_image
from .scoring import Throw


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@dataclass
class FrameLabel:
    frame_id: str
    image_sha256: str
    label_sha256: str
    created_at: str
    camera: dict
    calibration: dict
    homography: list | None = None
    points: list[dict] = field(default_factory=list)

    def to_json(self) -> bytes:
        payload = asdict(self)
        payload.pop("label_sha256", None)
        return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")

    def finalize(self) -> bytes:
        """Berechnet label_sha256 über die kanonischen Label-Bytes und
        liefert die finalen JSON-Bytes mit gesetztem Hash."""
        self.label_sha256 = sha256_bytes(self.to_json())
        return json.dumps(asdict(self), sort_keys=True, separators=(",", ":")).encode("utf-8")


@dataclass
class GroundTruthPoint:
    mm: tuple[float, float]
    throw: Throw

    def as_dict(self, calib: Calibration) -> dict:
        px, py = calib.to_image_px(*self.mm)
        return _point_dict(self, px, py)


def _point_dict(point: GroundTruthPoint, px: float, py: float) -> dict:
    return {"x_px": round(px, 2), "y_px": round(py, 2),
            "mm_x": round(point.mm[0], 2), "mm_y": round(point.mm[1], 2),
            "ring": point.throw.ring, "value": point.throw.value}


def augment(board_img: Image.Image, rng: random.Random, jitter_px: int = 12,
            noise: float = 6.0, perspective_frac: float = 0.0,
            rotation_deg: float = 0.0,
            board_circle: tuple[float, float, float] | None = None) -> tuple[Image.Image, np.ndarray]:
    """Skalierung, Verschiebung, Rotation, optionale Perspektive und Rauschen
    in einer Homographie H (Basisbild-Pixel -> Ausgabebild-Pixel).

    board_circle=(cx, cy, r_px) klemmt die Skalierung so, dass die Scheibe
    inklusive Jitter vollständig im Bild bleibt (kein Randabschnitt).
    rotation_deg begrenzt den Betrag einer zufälligen Drehung um die Bildmitte.
    Liefert (Bild, H). Label-Punkte werden über H abgebildet, damit auch bei
    Keystone-Verzerrung die Sollpositionen exakt bleiben.
    """
    w, h = board_img.size
    lo, hi = 0.85, 1.15
    if board_circle is not None:
        bcx, bcy, r_px = board_circle
        margin = min(bcx, bcy, w - bcx, h - bcy) - jitter_px
        if r_px > 0 and margin > 0:
            hi = min(hi, margin / r_px)
            lo = min(lo, hi)
        pivot = (bcx, bcy)
    else:
        pivot = (w / 2.0, h / 2.0)
    scale = rng.uniform(lo, hi)
    dx = rng.randint(-jitter_px, jitter_px)
    dy = rng.randint(-jitter_px, jitter_px)
    px0, py0 = pivot
    corners = [(0.0, 0.0), (float(w), 0.0), (float(w), float(h)), (0.0, float(h))]
    quad = [(px0 + (x - px0) * scale + dx, py0 + (y - py0) * scale + dy)
            for x, y in corners]
    if perspective_frac > 0:
        span = perspective_frac * min(w, h)
        quad = [(x + rng.uniform(-span, span), y + rng.uniform(-span, span))
                for x, y in quad]
    hom = rect_to_quad(w, h, quad)
    if rotation_deg > 0:
        theta = math.radians(rng.uniform(-rotation_deg, rotation_deg))
        cos_t, sin_t = math.cos(theta), math.sin(theta)
        cx, cy = pivot
        rot = np.asarray([[cos_t, -sin_t, cx - cos_t * cx + sin_t * cy],
                          [sin_t, cos_t, cy - sin_t * cx - cos_t * cy],
                          [0.0, 0.0, 1.0]], dtype=np.float64)
        hom = hom @ rot
    img = warp_image(board_img, hom)

    arr = np.asarray(img.convert("RGB")).astype(np.int16)
    arr = np.clip(arr + rng.gauss(0.0, noise), 0, 255).astype(np.uint8)
    return Image.fromarray(arr, "RGB"), hom


def generate_dataset(board_img: Image.Image, calib: Calibration, board: BoardModel,
                     n_frames: int, darts_per_frame: int, seed: int = 7,
                     sigma_mm: float = 60.0, perspective_frac: float = 0.0,
                     rotation_deg: float = 0.0):
    """Erzeugt n Frames mit zufälligen Treffern und SHA-gebundenen Labels."""
    rng = random.Random(seed)
    entries = []
    for i in range(n_frames):
        img, hom = augment(board_img, rng, perspective_frac=perspective_frac,
                           rotation_deg=rotation_deg,
                           board_circle=(calib.center_x, calib.center_y,
                                         board.r_board_edge * calib.scale))
        draw_img = img.convert("RGBA")
        layer = Image.new("RGBA", draw_img.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        marked: list[tuple[GroundTruthPoint, float, float]] = []
        for _ in range(darts_per_frame):
            mm = (rng.gauss(0, sigma_mm), rng.gauss(0, sigma_mm))
            ring, value = board.score_at(*mm)
            point = GroundTruthPoint(mm, Throw(ring, value))
            px, py = calib.to_image_px(*mm)
            px, py = happly(hom, px, py)
            marked.append((point, px, py))
            d.ellipse([px - 4, py - 4, px + 4, py + 4], fill=(255, 210, 0, 255))
        composed = Image.alpha_composite(draw_img, layer)

        buf = io.BytesIO()
        composed.save(buf, "PNG")
        png_bytes = buf.getvalue()

        label = FrameLabel(
            frame_id=f"frame-{seed}-{i:05d}",
            image_sha256=sha256_bytes(png_bytes),
            label_sha256="",
            created_at=datetime.now(timezone.utc).isoformat(),
            camera={"source": "synthetic", "seed": seed,
                    "perspective_frac": perspective_frac,
                    "rotation_deg": rotation_deg},
            calibration={"center_x": calib.center_x, "center_y": calib.center_y,
                         "scale": calib.scale},
            homography=[round(float(v), 9) for v in hom.reshape(-1)],
            points=[_point_dict(p, px, py) for p, px, py in marked],
        )
        label_json = label.finalize()
        entries.append((label.frame_id, png_bytes, label_json, label))
    return entries


def export_zip(entries, path: str | Path) -> Path:
    path = Path(path)
    manifest = {
        "format": "dartvision-trainer-dataset/1",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "frames": [
            {"frame_id": fid, "image": f"images/{fid}.png", "label": f"labels/{fid}.json",
             "image_sha256": e.image_sha256, "label_sha256": e.label_sha256}
            for fid, _, _, e in entries
        ],
    }
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for fid, png, label_json, _e in entries:
            zf.writestr(f"images/{fid}.png", png)
            zf.writestr(f"labels/{fid}.json", label_json)
        zf.writestr("manifest.json", json.dumps(manifest, indent=2, sort_keys=True))
    return path


def verify_zip(path: str | Path) -> dict:
    """Prüft Manifest + Hashes; liefert Anzahl ok/fehler.

    label_sha256 ist der Hash der kanonischen Label-Bytes ohne das
    label_sha256-Feld selbst (Schutz vor Zirkularität).
    """
    path = Path(path)
    ok = bad = 0
    with zipfile.ZipFile(path) as zf:
        manifest = json.loads(zf.read("manifest.json"))
        for frame in manifest["frames"]:
            img = zf.read(frame["image"])
            lab = json.loads(zf.read(frame["label"]))
            stored = lab.pop("label_sha256", None)
            recomputed = sha256_bytes(
                json.dumps(lab, sort_keys=True, separators=(",", ":")).encode("utf-8"))
            if sha256_bytes(img) == frame["image_sha256"] and \
               stored == frame["label_sha256"] and recomputed == stored:
                ok += 1
            else:
                bad += 1
    return {"ok": ok, "bad": bad, "total": ok + bad}
