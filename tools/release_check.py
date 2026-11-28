"""Release-Pruefstand: fuehrt alle Abnahmetore in einem Lauf aus und erzeugt
einen belegbasierten RELEASE-BERICHT.md (PASS/FAIL je Tor, SHA-256-Belege).

Alle Belege sind synthetisch (Simulation): Simulierte Treffer gelten laut
AGENTS.md nie als echte Treffer-Belege. Der Bericht weist darauf hin.
"""
from __future__ import annotations

import hashlib
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from trainer import __version__  # noqa: E402
from trainer.board import BoardModel  # noqa: E402
from trainer.dataset import export_zip, generate_dataset, verify_zip  # noqa: E402
from trainer.detector import detect_board, predict_point  # noqa: E402
from trainer.render import render_board  # noqa: E402
from trainer.replay import evaluate_zip  # noqa: E402
from trainer.scoring import GAME_MODES  # noqa: E402
from trainer.simulation import PlayerProfile, simulate_match  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]

Gates = list[tuple[str, bool, str]]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def gate_unit_tests() -> tuple[bool, str]:
    proc = subprocess.run([sys.executable, "-m", "pytest", "tests", "-q"],
                          capture_output=True, text=True, timeout=900, cwd=ROOT)
    lines = [ln for ln in proc.stdout.strip().splitlines() if ln.strip()]
    return proc.returncode == 0, lines[-1] if lines else "keine Ausgabe"


def gate_lint() -> tuple[bool, str]:
    proc = subprocess.run([sys.executable, "-m", "pyflakes", "trainer", "tools", "tests"],
                          capture_output=True, text=True, timeout=120, cwd=ROOT)
    real = [ln for ln in (proc.stdout or "").splitlines()
            if ln.strip() and "__init__.py" not in ln]
    return not real, f"{len(real)} Befunde" + ("; Re-Exports in __init__.py erlaubt" if not real else "")


def gate_engine_modes() -> tuple[bool, str]:
    board = BoardModel()
    bad = []
    for mode in GAME_MODES:
        for seed in (7, 21):
            r = simulate_match(mode, [PlayerProfile("A"), PlayerProfile("B")],
                               board, seed=seed)
            if r.winner not in ("A", "B") or r.turns <= 0 or r.turns >= 4000:
                bad.append(f"{mode}/s{seed}={r.winner},{r.turns}")
    return not bad, "8 Modi x 2 Seeds, Sieger in allen Partien" if not bad else "; ".join(bad)


def gate_detector_precision() -> tuple[bool, str]:
    board = BoardModel()
    base = render_board(board, size=700).convert("RGB")
    rot = base.rotate(23, resample=Image.BICUBIC, fillcolor=(96, 98, 104))
    canvas = Image.new("RGB", (860, 860), (96, 98, 104))
    canvas.paste(rot, (80, 80))
    draw = ImageDraw.Draw(canvas)
    for px, py in ((200, 300), (500, 250), (350, 600), (600, 520), (150, 500)):
        draw.ellipse([px - 5, py - 5, px + 5, py + 5], fill=(20, 20, 25))
    det = detect_board(canvas)
    if det is None:
        return False, "keine Detektion (gedreht + Darts)"
    c_err = max(abs(det.center[0] - 430), abs(det.center[1] - 430))
    r_err = abs(det.radius_px - 294) / 294
    ok = c_err < 3 and r_err < 0.03
    plain = detect_board(_plain_canvas(base))
    if plain is None:
        return False, "keine Detektion (normal)"
    pc = max(abs(plain.center[0] - 430), abs(plain.center[1] - 430))
    ok = ok and pc < 1.0
    return ok, f"normal Mitte {pc:.2f}px; 23grad+Darts Mitte {c_err:.2f}px, Radius {r_err:.2%}"


def _plain_canvas(base: Image.Image) -> Image.Image:
    canvas = Image.new("RGB", (860, 860), (96, 98, 104))
    canvas.paste(base, (80, 80))
    return canvas


def gate_dataset_integrity() -> tuple[bool, str]:
    board = BoardModel()
    sample = render_board(board, size=900).convert("RGBA")
    det = detect_board(sample.convert("RGB"))
    if det is None:
        return False, "Sample nicht erkannt"
    entries = generate_dataset(sample, det.to_calibration(), board,
                               n_frames=24, darts_per_frame=3, seed=4242)
    zp = export_zip(entries, ROOT / "evidence" / "release" / "trainingsdaten.zip")
    check = verify_zip(zp)
    return check["ok"] == check["total"] == 24 and check["bad"] == 0, \
        f"{check['ok']}/{check['total']} SHA-geprueft, {check['bad']} Fehler"


def _homo_accuracy(sample, calib, board, n_frames: int, seed: int,
                   perspective_frac: float = 0.0, rotation_deg: float = 0.0) -> float:
    ds = generate_dataset(sample, calib, board, n_frames=n_frames, darts_per_frame=3,
                          seed=seed, perspective_frac=perspective_frac,
                          rotation_deg=rotation_deg)
    zp = export_zip(ds, ROOT / "evidence" / "release" /
                    f"homo-p{int(perspective_frac*100)}-r{int(rotation_deg)}.zip")
    rep = evaluate_zip(zp, lambda png, label: predict_point(png, label, board,
                                                            use_homography=True))
    return rep.value_accuracy


def gate_homography_sweeps() -> tuple[bool, str]:
    board = BoardModel()
    sample = render_board(board, size=900).convert("RGBA")
    calib = detect_board(sample.convert("RGB")).to_calibration()
    cases = [
        ("Keystone 0%", dict(perspective_frac=0.0), 1.0, 9001),
        ("Keystone 3%", dict(perspective_frac=0.03), 1.0, 9003),
        ("Keystone 6%", dict(perspective_frac=0.06), 1.0, 9006),
        ("Keystone 15%", dict(perspective_frac=0.15), 0.95, 9015),
        ("Rotation 10grd", dict(rotation_deg=10.0), 1.0, 9010),
        ("Rotation 30grd", dict(rotation_deg=30.0), 0.95, 9030),
    ]
    bad, details = [], []
    for name, kw, gate, seed in cases:
        acc = _homo_accuracy(sample, calib, board, 8, seed, **kw)
        details.append(f"{name} {acc:.1%}")
        if acc < gate:
            bad.append(f"{name} {acc:.1%} < {gate:.0%}")
    return not bad, "; ".join(details) if not bad else "; ".join(bad)


def gate_performance() -> tuple[bool, str]:
    board = BoardModel()
    img = _plain_canvas(render_board(board, size=700).convert("RGB"))
    times = []
    for _ in range(4):
        t0 = time.perf_counter()
        detect_board(img)
        times.append(time.perf_counter() - t0)
    med = sorted(times)[len(times) // 2]
    return med < 0.6, f"Median {med*1000:.0f} ms/Frame (860x860, Grenze 600 ms)"


def gate_compile() -> tuple[bool, str]:
    files = sorted((ROOT / "trainer").glob("*.py")) + [
        ROOT / "tools" / "live_demo.py", ROOT / "tools" / "release_check.py"]
    import py_compile
    for f in files:
        py_compile.compile(str(f), doraise=True)
    return True, f"{len(files)} Module kompilieren"


def gate_packaging_consistency() -> tuple[bool, str]:
    iss = (ROOT / "tools" / "installer.iss").read_text(encoding="utf-8")
    version_iss = next(ln.split('"')[1] for ln in iss.splitlines()
                       if ln.startswith("#define MyAppVersion"))
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    ok = version_iss == __version__ and f"**{__version__}**" in readme
    return ok, f"__init__={__version__}, Installer={version_iss}, README={'ja' if f'**{__version__}**' in readme else 'nein'}"


GATE_RUNNERS = [
    ("Unit-Tests", gate_unit_tests),
    ("Lint (pyflakes)", gate_lint),
    ("Engine: 8 Modi mit Sieger", gate_engine_modes),
    ("Detector-Praezision", gate_detector_precision),
    ("Datensatz-Integritaet (SHA)", gate_dataset_integrity),
    ("Homographie-Sweeps", gate_homography_sweeps),
    ("Performance", gate_performance),
    ("Kompilierung", gate_compile),
    ("Paket-Konsistenz", gate_packaging_consistency),
]


def write_report(gates: Gates, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    lines = [
        "# RELEASE-BERICHT DartVision NEO Trainer",
        "",
        f"Erzeugt: {datetime.now(timezone.utc).isoformat()}",
        f"Version: {__version__}",
        f"Python: {sys.version.split()[0]}, numpy {np.__version__}, "
        f"Pillow {__import__('PIL').__version__}",
        "",
        "| Tor | Ergebnis | Detail |",
        "|---|---|---|",
    ]
    for name, ok, detail in gates:
        lines.append(f"| {name} | {'PASS' if ok else 'FAIL'} | {detail} |")
    n_ok = sum(1 for _, ok, _ in gates if ok)
    lines += [
        "",
        f"**Gesamt: {n_ok}/{len(gates)} Toere GRUEN**",
        "",
        "## SHA-256-Belege (Kernmodule)",
        "",
        "| Datei | SHA-256 |",
        "|---|---|",
    ]
    for f in sorted((ROOT / "trainer").glob("*.py")):
        lines.append(f"| trainer/{f.name} | {_sha256(f)} |")
    lines += [
        "",
        "## Grenzen der Belege",
        "",
        "- Alle Messungen stammen aus synthetischen Frames (Render + Augmentierung).",
        "- Simulierte Treffer gelten laut AGENTS.md nie als echte Treffer-Belege.",
        "- Die Android-App (Hauptprojekt) bleibt vom diesem Trainer-Bericht unberuehrt;",
        "  deren Release-Status wird ausschliesslich durch echte Geraete-Belege entschieden.",
        "- Bekannte Grenze: Radius-Fehler 5,5% bei Extremhelligkeit (0,55x/1,4x).",
        "",
    ]
    out = out_dir / "RELEASE-BERICHT.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    return out


def main() -> int:
    (ROOT / "evidence" / "release").mkdir(parents=True, exist_ok=True)
    gates: Gates = []
    for name, runner in GATE_RUNNERS:
        t0 = time.perf_counter()
        ok, detail = runner()
        gates.append((name, ok, detail))
        status = "PASS" if ok else "FAIL"
        print(f"[{status}] {name} ({time.perf_counter()-t0:.1f}s): {detail}")
    report = write_report(gates, ROOT / "evidence" / "release")
    n_ok = sum(1 for _, ok, _ in gates if ok)
    print(f"\nGesamt: {n_ok}/{len(gates)} Toere GRUEN")
    print(f"Bericht: {report}")
    return 0 if n_ok == len(gates) else 1


if __name__ == "__main__":
    raise SystemExit(main())
