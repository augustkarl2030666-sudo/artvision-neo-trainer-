"""Replay-Auswertung: vergleicht Detector-Vorhersagen mit Soll-Labels.

Metriken: Ring-Genauigkeit, Sektor-Genauigkeit, Wert-Genauigkeit und
Auslassungen — getrennt nach Ringen.
"""
from __future__ import annotations

import json
import zipfile
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class EvalReport:
    points_total: int = 0
    value_correct: int = 0
    ring_correct: int = 0
    sector_correct: int = 0
    missed: int = 0
    per_ring: dict = field(default_factory=dict)

    @property
    def value_accuracy(self) -> float:
        return self.value_correct / self.points_total if self.points_total else 0.0

    @property
    def ring_accuracy(self) -> float:
        return self.ring_correct / self.points_total if self.points_total else 0.0

    def summary(self) -> str:
        sector_acc = self.sector_correct / self.points_total if self.points_total else 0.0
        return (f"Punkte={self.points_total} "
                f"Wert-Genauigkeit={self.value_accuracy:.1%} "
                f"Ring-Genauigkeit={self.ring_accuracy:.1%} "
                f"Sektor-Genauigkeit={sector_acc:.1%} "
                f"Fehlend={self.missed}")


def _ring_of(label_ring: str) -> str:
    return {"1": "SINGLE", "D": "DOUBLE", "T": "TRIPLE", "B": "BULL",
            "MISS": "MISS"}.get(label_ring, label_ring)


def _sector_value(entry: dict) -> int:
    ring, value = entry["ring"], int(entry["value"])
    if ring == "B":
        return 25
    if ring == "MISS":
        return -1
    if ring == "D":
        return value // 2
    if ring == "T":
        return value // 3
    return value


def evaluate_zip(zip_path: str | Path, predictor) -> EvalReport:
    """predictor(png_bytes, label_dict) -> prediction dict | None.

    predictor erhält je Sollpunkt ein Dikt mit x_px/y_px und muss
    {"ring": ..., "value": ...} oder None liefern.
    """
    report = EvalReport()
    with zipfile.ZipFile(zip_path) as zf:
        manifest = json.loads(zf.read("manifest.json"))
        for frame in manifest["frames"]:
            png = zf.read(frame["image"])
            label = json.loads(zf.read(frame["label"]))
            for point in label["points"]:
                report.points_total += 1
                key = _ring_of(point["ring"])
                report.per_ring.setdefault(key, {"n": 0, "correct": 0})
                report.per_ring[key]["n"] += 1
                pred = predictor(png, {**label, "point": point})
                if pred is None:
                    report.missed += 1
                    continue
                if point["ring"] == pred.get("ring") and int(point["value"]) == int(pred.get("value", -1)):
                    report.value_correct += 1
                    report.per_ring[key]["correct"] += 1
                if _ring_of(point["ring"]) == _ring_of(pred.get("ring", "MISS")):
                    report.ring_correct += 1
                if _sector_value(point) == _sector_value(pred):
                    report.sector_correct += 1
    return report
