import numpy as np
from PIL import Image

from trainer.homography import (apply, apply_inverse, dlt_homography,
                                rect_to_quad, warp_image)


def test_identity_homography():
    h = dlt_homography([(0, 0), (10, 0), (10, 10), (0, 10)],
                       [(0, 0), (10, 0), (10, 10), (0, 10)])
    for x, y in ((0, 0), (5, 3), (10, 10)):
        gx, gy = apply(h, x, y)
        assert abs(gx - x) < 1e-9 and abs(gy - y) < 1e-9


def test_rect_to_quad_corners():
    quad = [(10, 5), (100, 0), (95, 90), (0, 105)]
    h = rect_to_quad(100, 100, quad)
    for src, dst in zip([(0, 0), (100, 0), (100, 100), (0, 100)], quad):
        gx, gy = apply(h, *src)
        assert abs(gx - dst[0]) < 1e-6 and abs(gy - dst[1]) < 1e-6


def test_roundtrip():
    quad = [(5, 3), (95, 8), (90, 98), (2, 92)]
    h = rect_to_quad(100, 100, quad)
    x, y = apply(h, 42, 17)
    bx, by = apply_inverse(h, x, y)
    assert abs(bx - 42) < 1e-6 and abs(by - 17) < 1e-6


def test_warp_identity_preserves_content():
    img = Image.new("RGB", (60, 60), (200, 30, 30))
    h = np.eye(3)
    out = warp_image(img, h, background=(0, 0, 0, 255))
    assert out.getpixel((30, 30))[:3] == (200, 30, 30)


def test_warp_moves_content_according_to_homography():
    img = Image.new("RGB", (100, 100), (200, 30, 30))
    quad = [(20, 20), (80, 20), (80, 80), (20, 80)]
    h = rect_to_quad(100, 100, quad)
    out = warp_image(img, h, background=(0, 0, 0, 255))
    assert out.getpixel((50, 50))[:3] == (200, 30, 30)   # innen
    assert out.getpixel((2, 2))[3] == 255 and out.getpixel((2, 2))[:3] == (0, 0, 0)  # außen Wand
