import numpy as np
from PIL import Image

from trainer.background import make_background_transparent


def _sample_image(size=200):
    img = Image.new("RGB", (size, size), (245, 245, 245))
    arr = np.asarray(img).copy()
    yy, xx = np.mgrid[0:size, 0:size]
    mask = (xx - 100) ** 2 + (yy - 100) ** 2 <= 70 ** 2
    arr[mask] = (20, 120, 60)
    return Image.fromarray(arr)


def test_corners_become_transparent():
    out = make_background_transparent(_sample_image(), feather=0)
    assert out.mode == "RGBA"
    assert out.getpixel((2, 2))[3] == 0
    assert out.getpixel((197, 197))[3] == 0


def test_board_center_stays_opaque():
    out = make_background_transparent(_sample_image(), feather=0)
    assert out.getpixel((100, 100))[3] == 255


def test_deterministic():
    a = make_background_transparent(_sample_image())
    b = make_background_transparent(_sample_image())
    assert list(a.getdata()) == list(b.getdata())
