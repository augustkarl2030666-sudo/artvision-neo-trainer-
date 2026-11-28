"""Einstiegspunkt: GUI oder Headless-Demo.

    python -m trainer.app          # GUI starten
    python -m trainer.app --demo   # Headless-Simulation ausgeben
"""
from __future__ import annotations

import argparse


def demo() -> int:
    from .board import BoardModel
    from .render import render_board, draw_hit
    from .simulation import PlayerProfile, simulate_match

    board = BoardModel()
    result = simulate_match("501", [PlayerProfile("Alice", sigma_mm=16),
                                     PlayerProfile("Bob", sigma_mm=24)], seed=42)
    print(f"Modus: {result.mode}  Züge: {result.turns}  Sieger: {result.winner}")
    for name, st in result.stats.items():
        print(f"  {name}: {st['punkte']} Punkte, 3-Dart-Ø {st['three_dart_avg']}, Darts {st['darts']}")
    img = render_board(board, size=800)
    from .board import Calibration
    calib = Calibration(img.width / 2, img.height / 2, (img.width / 2 * 0.92) / board.r_board_edge)
    for d in result.darts[-9:]:
        img = draw_hit(img, calib, *d.mm,
                       label=board.ring_label(d.throw.ring, d.throw.value))
    img.convert("RGB").save("demo-simulation.png")
    print("Visualisierung: demo-simulation.png")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser("dartvision-trainer")
    parser.add_argument("--demo", action="store_true", help="Headless-Simulation mit Bildausgabe")
    args = parser.parse_args()
    if args.demo:
        return demo()
    from .gui import main as gui_main
    gui_main()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
