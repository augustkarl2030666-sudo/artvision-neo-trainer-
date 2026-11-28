"""Erzeugt ein Beispiel-Scheibenfoto (synthetisch, Standardmaße).

Aufruf:  python samples/make_sample.py [ausgabe.png]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from trainer.render import render_board  # noqa: E402


def main() -> int:
    out = sys.argv[1] if len(sys.argv) > 1 else "samples/sample-board.png"
    render_board(size=900).convert("RGB").save(out)
    print(f"Gespeichert: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
