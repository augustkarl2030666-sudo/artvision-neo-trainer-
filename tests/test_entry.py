"""Regression: run.py ist der PyInstaller-Einstiegspunkt und muss als
direkt ausgefuehrtes Skript funktionieren (kein relativer Import)."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_run_py_script_entry_demo(tmp_path):
    result = subprocess.run(
        [sys.executable, str(ROOT / "run.py"), "--demo"],
        cwd=tmp_path, capture_output=True, text=True, timeout=300)
    assert result.returncode == 0, result.stderr
    assert "Sieger" in result.stdout
    assert (tmp_path / "demo-simulation.png").exists()


def test_module_entry_demo_still_works(tmp_path):
    result = subprocess.run(
        [sys.executable, "-m", "trainer.app", "--demo"],
        cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert result.returncode == 0, result.stderr
