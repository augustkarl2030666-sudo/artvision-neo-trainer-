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


def _sample_on_wall(size=700, wall=(96, 98, 104)):
    board = BoardModel()
    board_img = render_board(board, size=size)
    canvas = Image.new("RGB", (size + 160, size + 160), wall)
    canvas.paste(board_img.convert("RGB"), (80, 80))
    return canvas, 80 + size / 2, size / 2 - size * 0.08


def test_detect_robust_noise():
    import numpy as np
    from PIL import ImageFilter

    img, cx, r = _sample_on_wall()
    arr = np.asarray(img).astype(np.int16)
    rng = np.random.default_rng(5)
    arr = np.clip(arr + rng.integers(-14, 15, arr.shape), 0, 255).astype(np.uint8)
    noisy = Image.fromarray(arr).filter(ImageFilter.GaussianBlur(1.2))
    det = detect_board(noisy)
    assert det is not None
    assert abs(det.center[0] - cx) < r * 0.05 and abs(det.center[1] - cx) < r * 0.05
    assert abs(det.radius_px - r) < r * 0.08


def test_detect_robust_scale_and_brightness():
    img, cx, r = _sample_on_wall()
    small = img.resize((img.width // 2, img.height // 2))
    det = detect_board(small)
    assert det is not None
    assert abs(det.center[0] * 2 - cx) < r * 0.08
    assert abs(det.radius_px * 2 - r) < r * 0.10

    from PIL import ImageEnhance
    dark = ImageEnhance.Brightness(img).enhance(0.55)
    det2 = detect_board(dark)
    assert det2 is not None
    assert abs(det2.center[0] - cx) < r * 0.06
    assert abs(det2.radius_px - r) < r * 0.10


def test_detect_offcenter_wall_not_gray():
    img, cx, r = _sample_on_wall(size=560, wall=(120, 100, 90))
    det = detect_board(img)
    assert det is not None
    assert abs(det.center[0] - cx) < r * 0.06 and abs(det.center[1] - cx) < r * 0.06


def test_detect_rotated_with_dart_occlusions():
    from PIL import ImageDraw

    board = BoardModel()
    base = render_board(board, size=700).convert("RGB")
    rot = base.rotate(23, resample=Image.BICUBIC, fillcolor=(96, 98, 104))
    canvas = Image.new("RGB", (860, 860), (96, 98, 104))
    canvas.paste(rot, (80, 80))
    draw = ImageDraw.Draw(canvas)
    for px, py in ((200, 300), (500, 250), (350, 600), (600, 520), (150, 500)):
        draw.ellipse([px - 5, py - 5, px + 5, py + 5], fill=(20, 20, 25))
    det = detect_board(canvas)
    assert det is not None
    assert abs(det.center[0] - 430) < 3 and abs(det.center[1] - 430) < 3
    assert abs(det.radius_px - 294) < 294 * 0.03
