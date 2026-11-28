from trainer.cache import OfflineCache


def test_put_and_verify(tmp_path):
    cache = OfflineCache(tmp_path / "cache")
    entry = cache.put_bytes("board-image", b"png-bytes", "board.png")
    assert entry.sha256
    assert cache.verify()["ok"] == 1
    assert cache.find_by_sha(entry.sha256)["name"] == "board.png"


def test_clear_kind(tmp_path):
    cache = OfflineCache(tmp_path / "cache")
    cache.put_bytes("dataset", b"zip", "ds.zip")
    cache.put_bytes("calibration", b"{}", "cal.json")
    removed = cache.clear("dataset")
    assert removed == 1
    assert len(cache.entries("calibration")) == 1
    assert len(cache.entries()) == 1


def test_tamper_detection(tmp_path):
    cache = OfflineCache(tmp_path / "cache")
    entry = cache.put_bytes("board-image", b"aaa", "a.png")
    (tmp_path / "cache" / "images" / "a.png").write_bytes(b"bbb")
    result = cache.verify()
    assert result["bad"] == 1 and result["ok"] == 0
