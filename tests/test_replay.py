from trainer.board import BoardModel, Calibration
from trainer.dataset import export_zip, generate_dataset
from trainer.replay import evaluate_zip
from trainer.render import render_board


def _make_zip(tmp_path):
    board = BoardModel()
    img = render_board(board, size=400)
    calib = Calibration(200, 200, 1.0)
    entries = generate_dataset(img, calib, board, n_frames=3, darts_per_frame=4, seed=6)
    return export_zip(entries, tmp_path / "ds.zip")


def test_oracle_predictor_scores_full_accuracy(tmp_path):
    zpath = _make_zip(tmp_path)

    def oracle(png_bytes, label):
        point = label["point"]
        return {"ring": point["ring"], "value": point["value"]}

    report = evaluate_zip(zpath, oracle)
    assert report.points_total == 12
    assert report.value_accuracy == 1.0
    assert report.ring_accuracy == 1.0
    assert report.missed == 0


def test_missing_predictions_counted(tmp_path):
    zpath = _make_zip(tmp_path)
    report = evaluate_zip(zpath, lambda png, label: None)
    assert report.missed == report.points_total
    assert report.value_accuracy == 0.0


def test_sector_accuracy_populated(tmp_path):
    zpath = _make_zip(tmp_path)

    def oracle(png_bytes, label):
        point = label["point"]
        return {"ring": point["ring"], "value": point["value"]}

    report = evaluate_zip(zpath, oracle)
    assert report.sector_correct == report.points_total
