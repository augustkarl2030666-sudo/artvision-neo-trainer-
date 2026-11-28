from trainer.board import BoardModel, Calibration
from trainer.render import render_board, draw_hit
from trainer.simulation import (PlayerProfile, heatmap, simulate_match,
                                sample_throw)


def _profiles():
    return [PlayerProfile("Alice", aim=(0, -103), sigma_mm=10, sigma_ring=4),
            PlayerProfile("Bob", aim=(0, -103), sigma_mm=22, sigma_ring=8)]


def test_sample_throw_deterministic_with_seed():
    import random
    p = PlayerProfile("X")
    a = sample_throw(p, random.Random(1))
    b = sample_throw(p, random.Random(1))
    assert a == b


def test_simulate_match_finishes_with_winner():
    result = simulate_match("501", _profiles(), seed=1234)
    assert result.winner in ("Alice", "Bob")
    assert result.turns > 0
    assert len(result.darts) >= 3


def test_match_is_reproducible_with_same_seed():
    r1 = simulate_match("301", _profiles(), seed=99)
    r2 = simulate_match("301", _profiles(), seed=99)
    assert r1.winner == r2.winner
    assert [(d.mm, d.throw.ring, d.throw.value) for d in r1.darts] == \
           [(d.mm, d.throw.ring, d.throw.value) for d in r2.darts]


def test_stats_structure():
    result = simulate_match("Count-Up", _profiles()[:1],
                            options={"target": 300}, seed=5)
    stats = result.stats["Alice"]
    for key in ("darts", "punkte", "three_dart_avg", "first9_avg", "doubles_thrown"):
        assert key in stats


def test_heatmap_overlay_size():
    board = BoardModel()
    calib = Calibration(240, 240, 1.0)
    result = simulate_match("Count-Up", _profiles()[:1], options={"target": 100}, seed=3)
    hm = heatmap(result.darts, board, calib, size=480)
    assert hm.size == (480, 480)


def test_draw_hit_places_marker():
    board = BoardModel()
    img = render_board(board, size=600)
    calib = Calibration(300, 300, 1.2)
    out = draw_hit(img, calib, 0, -103, label="T20")
    assert out.size == img.size
    px = out.getpixel((300, int(300 - 103 * 1.2)))
    assert px[0] > 200 and px[1] > 150
