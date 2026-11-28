"""Trainingsdatensätze: synthetische Frames mit Soll-Labels, SHA-Bindung und Export.

Jeder Frame (PNG) wird von einer label.json begleitet, die die SHA-256 des
Bildes und aller Sollpunkte bindet. Leakage-frei: Bildbytes und Labelbytes
werden getrennt gehasht und im Manifest referenziert.
"""
from __future__ import annotations

import hashlib
import io
import json
import random
import zipfile
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from .board import BoardModel, Calibration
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
        return {"x_px": round(px, 2), "y_px": round(py, 2),
                "mm_x": round(self.mm[0], 2), "mm_y": round(self.mm[1], 2),
                "ring": self.throw.ring, "value": self.throw.value}


def augment(board_img: Image.Image, rng: random.Random, jitter_px: int = 12,
            noise: float = 6.0) -> tuple[Image.Image, tuple[float, float], float]:
    """Skalierungs-/Verschiebungs-/Rauschvariation; liefert Bild plus Parameter."""
    base = board_img.copy()
    scale = rng.uniform(0.85, 1.15)
    w, h = base.size
    img = base.resize((int(w * scale), int(h * scale)), Image.BILINEAR)
    dx = rng.randint(-jitter_px, jitter_px)
    dy = rng.randint(-jitter_px, jitter_px)
    canvas = Image.new("RGBA", (w, h), (110, 110, 114, 255))
    if img.mode == "RGBA":
        canvas.paste(img, (dx, dy), img)
    else:
        canvas.paste(img, (dx, dy))

    arr = np.asarray(canvas.convert("RGB")).astype(np.int16)
    arr = np.clip(arr + rng.gauss(0.0, noise), 0, 255).astype(np.uint8)
    return Image.fromarray(arr, "RGB"), (float(dx), float(dy)), scale


def generate_dataset(board_img: Image.Image, calib: Calibration, board: BoardModel,
                     n_frames: int, darts_per_frame: int, seed: int = 7,
                     sigma_mm: float = 60.0):
    """Erzeugt n Frames mit zufälligen Treffern und SHA-gebundenen Labels."""
    rng = random.Random(seed)
    entries = []
    for i in range(n_frames):
        img, (dx, dy), scale = augment(board_img, rng)
        draw_img = img.convert("RGBA")
        layer = Image.new("RGBA", draw_img.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        points: list[GroundTruthPoint] = []
        for _ in range(darts_per_frame):
            mm = (rng.gauss(0, sigma_mm), rng.gauss(0, sigma_mm))
            ring, value = board.score_at(*mm)
            points.append(GroundTruthPoint(mm, Throw(ring, value)))
            px, py = calib.to_image_px(*mm)
            px, py = px * scale + dx, py * scale + dy
            d.ellipse([px - 4, py - 4, px + 4, py + 4], fill=(255, 210, 0, 255))
        composed = Image.alpha_composite(draw_img, layer)

        buf = io.BytesIO()
        composed.save(buf, "PNG")
        png_bytes = buf.getvalue()

        calib_shifted = Calibration(
            center_x=calib.center_x * scale + dx,
            center_y=calib.center_y * scale + dy,
            scale=calib.scale * scale,
        )
        label = FrameLabel(
            frame_id=f"frame-{seed}-{i:05d}",
            image_sha256=sha256_bytes(png_bytes),
            label_sha256="",
            created_at=datetime.now(timezone.utc).isoformat(),
            camera={"source": "synthetic", "seed": seed,
                    "augment": {"dx": dx, "dy": dy, "scale": round(scale, 4)}},
            calibration={"center_x": calib_shifted.center_x, "center_y": calib_shifted.center_y,
                         "scale": calib_shifted.scale},
            points=[p.as_dict(calib_shifted) for p in points],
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
