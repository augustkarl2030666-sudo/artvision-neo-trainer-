from PIL import Image

from trainer.board import BoardModel
from trainer.detector import detect_board
from trainer.render import render_board


def test_detect_synthetic_board():
    board = BoardModel()
    size = 600
    board_img = render_board(board, size=size)
    canvas = Image.new("RGB", (size + 200, size + 200), (210, 210, 210))
    canvas.paste(board_img.convert("RGB"), (100, 100))
    det = detect_board(canvas)
    assert det is not None
    cx, cy = det.center
    assert abs(cx - 400) < 25 and abs(cy - 400) < 25
    expected_r = (size / 2 - size * 0.08)  # gerenderter Außenradius in px
    assert abs(det.radius_px - expected_r) < expected_r * 0.15


def test_detect_returns_none_on_noise():
    import numpy as np
    rng = np.random.default_rng(0)
    img = Image.fromarray(rng.integers(0, 255, (120, 120, 3), dtype=np.uint8))
    det = detect_board(img)
    assert det is None or det.confidence < 0.9
