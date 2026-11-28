import io
import zipfile

from trainer.board import BoardModel, Calibration
from trainer.dataset import (export_zip, generate_dataset, sha256_bytes,
                             verify_zip)
from trainer.render import render_board


def _setup():
    board = BoardModel()
    img = render_board(board, size=400)
    calib = Calibration(200, 200, 1.0)
    return board, img, calib


def test_generate_and_verify_roundtrip(tmp_path):
    board, img, calib = _setup()
    entries = generate_dataset(img, calib, board, n_frames=4, darts_per_frame=3, seed=11)
    assert len(entries) == 4
    out = export_zip(entries, tmp_path / "ds.zip")
    assert out.exists()
    check = verify_zip(out)
    assert check["total"] == 4 and check["bad"] == 0


def test_label_binds_image_sha():
    import json as _json
    board, img, calib = _setup()
    entries = generate_dataset(img, calib, board, n_frames=1, darts_per_frame=2, seed=5)
    fid, png, label_json, label = entries[0]
    assert label.image_sha256 == sha256_bytes(png)
    canonical = dict(_json.loads(label_json))
    canonical.pop("label_sha256")
    recomputed = sha256_bytes(_json.dumps(canonical, sort_keys=True,
                                          separators=(",", ":")).encode("utf-8"))
    assert label.label_sha256 == recomputed
    assert len(label.points) == 2


def test_points_are_valid_scores():
    board, img, calib = _setup()
    entries = generate_dataset(img, calib, board, n_frames=3, darts_per_frame=6, seed=2)
    for _fid, _png, _json, label in entries:
        for p in label.points:
            assert p["ring"] in ("1", "D", "T", "B", "MISS")
            if p["ring"] != "MISS":
                assert p["value"] > 0
            else:
                assert p["value"] == 0


def test_manifest_in_zip(tmp_path):
    board, img, calib = _setup()
    entries = generate_dataset(img, calib, board, n_frames=2, darts_per_frame=1, seed=8)
    out = export_zip(entries, tmp_path / "ds.zip")
    with zipfile.ZipFile(out) as zf:
        manifest = zf.read("manifest.json")
        assert b"dartvision-trainer-dataset/1" in manifest
