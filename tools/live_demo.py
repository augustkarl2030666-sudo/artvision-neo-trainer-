"""Headless-Live-Prüfstand: komplette Vorführung ohne GUI.

Aufruf:  python tools/live_demo.py
Erzeugt Belege unter evidence/live-demo/<Zeit>/ und Protokollausgaben.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PIL import Image

from trainer.board import BoardModel
from trainer.background import make_background_transparent
from trainer.dataset import export_zip, generate_dataset, verify_zip
from trainer.detector import detect_board, predict_point
from trainer.replay import evaluate_zip
from trainer.render import draw_hit
from trainer.simulation import PlayerProfile, simulate_match


def main() -> int:
    stamp = datetime.now().strftime("%H%M%S")
    out = ROOT / "evidence" / "live-demo" / stamp
    out.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    log = lambda text: (lines.append(text), print(text))  # noqa: E731

    board = BoardModel()
    log("== LIVE-DEMO DartVision NEO Trainer ==")

    # 1) Board-Erkennung am Beispielbild
    sample = Image.open(ROOT / "samples" / "sample-board.png").convert("RGB")
    det = detect_board(sample)
    assert det is not None
    err_x = abs(det.center[0] - sample.width / 2)
    err_y = abs(det.center[1] - sample.height / 2)
    log(f"1) ERKENNUNG: Mitte=({det.center[0]:.1f},{det.center[1]:.1f}) "
        f"Fehler=({err_x:.1f},{err_y:.1f})px r={det.radius_px:.0f}px "
        f"Konfidenz={det.confidence:.2f} [{det.source}]")
    calib = det.to_calibration()

    # 2) Transparenz
    alpha_img = make_background_transparent(sample)
    corner_alpha = alpha_img.getpixel((3, 3))[3]
    center_alpha = alpha_img.getpixel((sample.width // 2, sample.height // 2))[3]
    alpha_img.save(out / "board-transparent.png")
    log(f"2) TRANSPARENZ: Eckpixel-Alpha={corner_alpha} (soll 0), "
        f"Mittelpunkt-Alpha={center_alpha} (soll 255)")

    # 3) Komplette 501-Partie, jeder Besuch als Bild
    profiles = [PlayerProfile("Du", aim=(0, -103), sigma_mm=14, sigma_ring=6),
                PlayerProfile("Gegner", aim=(0, -103), sigma_mm=22, sigma_ring=8)]
    result = simulate_match("501", profiles, board, seed=2801)
    log(f"3) PARTIE 501: {result.turns} Zuege, Sieger={result.winner}")
    log("   Statistik:")
    for name, st in result.stats.items():
        log(f"   - {name}: 3-Dart-Oe {st['three_dart_avg']} | First9 {st['first9_avg']} "
            f"| Darts {st['darts']} | Punkte {st['punkte']}")

    visits: dict[str, list] = {}
    for d in result.darts:
        visits.setdefault(d.player, []).append(d)
    max_visits = max(len(v) for v in visits.values())
    frames = []
    for v in range(0, max_visits, 2):
        img = sample.copy()
        for player in visits:
            for d in visits[player][max(0, v - 1):v + 1]:
                img = draw_hit(img, calib, *d.mm, radius_mm=8,
                               label=board.ring_label(d.throw.ring, d.throw.value),
                               label_size=max(24, sample.width // 22))
        frames.append(img)
    cols = min(4, len(frames))
    rows = (len(frames) + cols - 1) // cols
    strip = Image.new("RGB", (sample.width * cols, sample.height * rows), (20, 20, 24))
    for i, img in enumerate(frames):
        strip.paste(img.convert("RGB"), ((i % cols) * sample.width, (i // cols) * sample.height))
    strip.thumbnail((2200, 2200))
    strip.save(out / "match-live-sequence.png")
    log(f"   -> match-live-sequence.png ({len(frames)} Besuchs-Paare, {cols}x{rows}-Raster, Darts gelb mit Feldlabel)")

    final_img = sample.copy()
    for d in result.darts:
        final_img = draw_hit(final_img, calib, *d.mm, radius_mm=5)
    final_img.convert("RGB").save(out / "match-all-hits.png")

    # 4) Trainingsdatensatz + Integritaet
    entries = generate_dataset(sample, calib, board, n_frames=24, darts_per_frame=3, seed=4242)
    zpath = export_zip(entries, out / "trainingsdaten.zip")
    check = verify_zip(zpath)
    log(f"4) DATENSATZ: {check['ok']}/{check['total']} Frames SHA-geprueft OK, {check['bad']} Fehler")

    # 5) Perspektiv-Sweep: Detector (affin) gegen Homographie-Obergrenze
    log("5) PERSPEKTIV-SWEEP (Wert-Genauigkeit):")
    log("   Keystone  affiner-Detector  mit-Homographie")
    for frac in (0.0, 0.03, 0.06):
        ds = generate_dataset(sample, calib, board, n_frames=12, darts_per_frame=3,
                              seed=4242 + int(frac * 1000), perspective_frac=frac)
        zpath_sweep = export_zip(ds, out / f"sweep-keystone-{int(frac * 1000):02d}.zip")

        def affin(png_bytes, label):
            return predict_point(png_bytes, label, board, use_homography=False)

        def homo(png_bytes, label):
            return predict_point(png_bytes, label, board, use_homography=True)

        r_affin = evaluate_zip(zpath_sweep, affin)
        r_homo = evaluate_zip(zpath_sweep, homo)
        log(f"   {int(frac * 100):3d}%       {r_affin.value_accuracy:6.1%}          "
            f"{r_homo.value_accuracy:6.1%}")

    report = evaluate_zip(zpath, lambda png, label: predict_point(png, label, board))
    log(f"   Basis-Detector (24 Frames, ohne Keystone): {report.summary()}")
    log(f"   je Ring: {json.dumps(report.per_ring, ensure_ascii=False)}")

    log("6) ROTATIONS-SWEEP (Wert-Genauigkeit, Kamera schief):")
    log("   Grad      affiner-Detector  mit-Homographie")
    for deg in (0, 5, 10):
        ds = generate_dataset(sample, calib, board, n_frames=12, darts_per_frame=3,
                              seed=5252 + deg * 10, rotation_deg=deg)
        zpath_rot = export_zip(ds, out / f"sweep-rotation-{deg:02d}.zip")
        r_affin = evaluate_zip(zpath_rot, lambda png, label: predict_point(png, label, board, use_homography=False))
        r_homo = evaluate_zip(zpath_rot, lambda png, label: predict_point(png, label, board, use_homography=True))
        log(f"   {deg:3d}°       {r_affin.value_accuracy:6.1%}          {r_homo.value_accuracy:6.1%}")

    (out / "PROTOKOLL.txt").write_text("\n".join(lines), encoding="utf-8")
    log(f"== FERTIG: Belege in evidence/live-demo/{stamp}/ ==")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
