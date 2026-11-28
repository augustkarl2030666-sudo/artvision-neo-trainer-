"""Baut die Windows-EXE mit PyInstaller und schreibt einen Beleg-Receipt.

Philosophie wie build-apk.py im Hauptprojekt:
- exakt gepinnte Werkzeugversionen (requirements.txt)
- Prüfung der Umgebung vor dem Start
- SHA-256 des Ergebnisses in evidence/<Datum>/build-<Zeit>/receipt.json

Aufruf:  python tools/build_exe.py
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIRED_PYTHON = (3, 10)


def fail(message: str) -> None:
    print(f"BUILD ABORTED: {message}")
    raise SystemExit(1)


def check_environment() -> None:
    if sys.platform != "win32":
        print("Hinweis: Die EXE-Erzeugung ist für Windows vorgesehen; "
              "auf anderen Systemen läuft der Build ohne Installer-Schritt.")
    if sys.version_info < REQUIRED_PYTHON:
        fail(f"Python >= {REQUIRED_PYTHON[0]}.{REQUIRED_PYTHON[1]} erforderlich, "
             f"gefunden {sys.version_info[:3]}")
    import importlib.util
    for mod in ("numpy", "PIL"):
        if importlib.util.find_spec(mod) is None:
            fail("Abhängigkeiten fehlen. Erst ausführen: pip install -r requirements.txt")


def run_tests() -> None:
    print("== Unit-Tests ==")
    result = subprocess.run([sys.executable, "-m", "pytest", "tests", "-q"],
                            cwd=ROOT)
    if result.returncode != 0:
        fail("Unit-Tests fehlgeschlagen. EXE-Build abgebrochen.")


def build_exe() -> Path:
    print("== PyInstaller ==")
    dist = ROOT / "dist" / "DartVisionTrainer"
    work = ROOT / "build" / "pyinstaller"
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--name", "DartVisionTrainer",
        "--windowed",
        "--noconfirm",
        "--workpath", str(work),
        "--distpath", str(dist.parent),
        "--specpath", str(ROOT / "build"),
        str(ROOT / "trainer" / "app.py"),
    ]
    result = subprocess.run(cmd, cwd=ROOT)
    if result.returncode != 0:
        fail("PyInstaller fehlgeschlagen.")
    exe = dist / "DartVisionTrainer.exe"
    if not exe.exists():
        fail(f"EXE nicht gefunden: {exe}")
    return exe


def write_receipt(exe: Path) -> Path:
    stamp = datetime.now().strftime("%Y-%m-%d/%H%M%S")
    evidence = ROOT / "evidence" / stamp
    evidence.mkdir(parents=True, exist_ok=True)

    def sha256(path: Path) -> str:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()

    receipt = {
        "result": "PASS",
        "created_at": datetime.now().isoformat(),
        "python": ".".join(map(str, sys.version_info[:3])),
        "exe": str(exe),
        "exe_sha256": sha256(exe),
        "format": "dartvision-trainer-build-receipt/1",
    }
    path = evidence / "receipt.json"
    path.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print(f"Receipt: {path}")
    print(f"EXE-SHA256: {receipt['exe_sha256']}")
    return path


def main() -> int:
    start = time.time()
    check_environment()
    run_tests()
    exe = build_exe()
    write_receipt(exe)
    print(f"BUILD SUCCESSFUL in {time.time() - start:.0f}s -> {exe}")
    print("Nächster Schritt (optional, Windows): "
          "installer.iss mit Inno Setup (ISCC.exe) bauen -> DartVisionTrainer-Setup.exe")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
