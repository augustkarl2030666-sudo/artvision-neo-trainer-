from trainer.board import BoardModel, Calibration


def test_sector_order_top_is_20():
    board = BoardModel()
    assert board.sector_at(0.0, -100.0) == 20


def test_sector_clockwise_sequence():
    board = BoardModel()
    import math
    for i, expected in enumerate((20, 1, 18)):
        angle = math.radians(i * 18)
        mx, my = 100 * math.sin(angle), -100 * math.cos(angle)
        assert board.sector_at(mx, my) == expected


def test_triple_top():
    board = BoardModel()
    assert board.score_at(0.0, -103.0) == ("T", 60)


def test_double_ring():
    board = BoardModel()
    assert board.score_at(0.0, -166.0) == ("D", 40)


def test_bulls():
    board = BoardModel()
    assert board.score_at(0.0, 0.0) == ("B", 50)
    assert board.score_at(0.0, -10.0) == ("B", 25)


def test_miss_outside():
    board = BoardModel()
    ring, value = board.score_at(0.0, -230.0)
    assert (ring, value) == ("MISS", 0)


def test_dark_outer_ring_is_single():
    board = BoardModel()
    assert board.score_at(0.0, -180.0) == ("1", 20)


def test_single_20():
    board = BoardModel()
    assert board.score_at(0.0, -120.0) == ("1", 20)


def test_calibration_roundtrip():
    calib = Calibration(300, 200, 1.5)
    px, py = calib.to_image_px(40.0, -80.0)
    mx, my = calib.to_board_mm(px, py)
    assert abs(mx - 40.0) < 1e-9 and abs(my + 80.0) < 1e-9


def test_ring_label():
    board = BoardModel()
    assert board.ring_label("T", 60) == "T20"
    assert board.ring_label("D", 40) == "D20"
    assert board.ring_label("1", 5) == "5"
    assert board.ring_label("B", 50) == "BULL"
    assert board.ring_label("B", 25) == "25"
    assert board.ring_label("MISS", 0) == "MISS"
