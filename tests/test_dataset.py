import math
import random
import zipfile

import numpy as np
from PIL import Image

from trainer.board import BoardModel, Calibration
from trainer.dataset import (augment, export_zip, generate_dataset, sha256_bytes,
                             verify_zip)
from trainer.homography import apply as happly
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


def test_perspective_labels_consistent_with_homography():
    import numpy as np

    from trainer.homography import apply as h_apply

    board, img, calib = _setup()
    entries = generate_dataset(img, calib, board, n_frames=3, darts_per_frame=2,
                               seed=21, perspective_frac=0.05)
    for _fid, _png, _json, label in entries:
        h = np.asarray(label.homography, dtype=float).reshape(3, 3)
        assert label.camera["perspective_frac"] == 0.05
        for p in label.points:
            bx, by = calib.to_image_px(p["mm_x"], p["mm_y"])
            ux, uy = h_apply(h, bx, by)
            assert abs(ux - p["x_px"]) < 0.05 and abs(uy - p["y_px"]) < 0.05


def test_perspective_dataset_verifies(tmp_path):
    board, img, calib = _setup()
    entries = generate_dataset(img, calib, board, n_frames=4, darts_per_frame=2,
                               seed=33, perspective_frac=0.06)
    out = export_zip(entries, tmp_path / "persp.zip")
    check = verify_zip(out)
    assert check["bad"] == 0 and check["total"] == 4


def test_rotation_labels_consistent_with_homography():
    import numpy as np

    from trainer.homography import apply as h_apply

    board, img, calib = _setup()
    entries = generate_dataset(img, calib, board, n_frames=3, darts_per_frame=2,
                               seed=44, rotation_deg=8.0)
    for _fid, _png, _json, label in entries:
        assert label.camera["rotation_deg"] == 8.0
        h = np.asarray(label.homography, dtype=float).reshape(3, 3)
        for p in label.points:
            bx, by = calib.to_image_px(p["mm_x"], p["mm_y"])
            ux, uy = h_apply(h, bx, by)
            assert abs(ux - p["x_px"]) < 0.05 and abs(uy - p["y_px"]) < 0.05


def test_rotation_offcenter_board_stays_in_frame():
    board, _, _ = _setup()
    w, h = 1100, 900
    img = Image.new("RGB", (w, h), (96, 98, 104))
    img.paste(render_board(board, size=700).convert("RGB"), (10, 100))
    bcx, bcy, r_px = 360.0, 450.0, 287.6
    for seed in range(6):
        rng = random.Random(300 + seed)
        _, hom = augment(img, rng, rotation_deg=30.0, board_circle=(bcx, bcy, r_px))
        for a in np.linspace(0, 2 * np.pi, 24, endpoint=False):
            x, y = happly(hom, bcx + r_px * math.cos(a), bcy + r_px * math.sin(a))
            assert 0 <= x < w and 0 <= y < h, (seed, x, y)


def test_rotation_homography_path_recovers_value():
    import json as _json
    import tempfile
    import zipfile
    from pathlib import Path

    from trainer.dataset import export_zip
    from trainer.detector import predict_point

    board, img, calib = _setup()
    entries = generate_dataset(img, calib, board, n_frames=4, darts_per_frame=3,
                               seed=45, rotation_deg=10.0)
    with tempfile.TemporaryDirectory() as d:
        path = export_zip(entries, Path(d) / "rot.zip")
        with zipfile.ZipFile(path) as zf:
            manifest = _json.loads(zf.read("manifest.json"))
            homo_ok = total = 0
            for frame in manifest["frames"]:
                png = zf.read(frame["image"])
                label = _json.loads(zf.read(frame["label"]))
                for point in label["points"]:
                    total += 1
                    pred = predict_point(png, {**label, "point": point}, board,
                                         use_homography=True)
                    if pred and pred["ring"] == point["ring"] and pred["value"] == point["value"]:
                        homo_ok += 1
            assert homo_ok >= total - 2, (homo_ok, total)


def test_homography_path_extreme_keystone():
    import json as _json
    import tempfile
    from pathlib import Path

    from trainer.detector import predict_point

    board, img, calib = _setup()
    entries = generate_dataset(img, calib, board, n_frames=4, darts_per_frame=3,
                               seed=46, perspective_frac=0.15)
    with tempfile.TemporaryDirectory() as d:
        path = export_zip(entries, Path(d) / "keystone.zip")
        with zipfile.ZipFile(path) as zf:
            manifest = _json.loads(zf.read("manifest.json"))
            homo_ok = total = 0
            for frame in manifest["frames"]:
                png = zf.read(frame["image"])
                label = _json.loads(zf.read(frame["label"]))
                for point in label["points"]:
                    total += 1
                    pred = predict_point(png, {**label, "point": point}, board,
                                         use_homography=True)
                    if pred and pred["ring"] == point["ring"] and pred["value"] == point["value"]:
                        homo_ok += 1
            assert homo_ok >= total - 1, (homo_ok, total)
