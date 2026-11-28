"""Offline-Cache: verwaltet Bilder, Kalibrierungen und Datensätze lokal.

Kein Netzwerkzugriff; alle Daten liegen unter einem Projektordner.
"""
from __future__ import annotations

import hashlib
import json
import shutil
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


@dataclass
class CacheEntry:
    kind: str            # "board-image", "board-alpha", "dataset", "calibration"
    name: str
    sha256: str
    created_at: str
    path: str

    def as_dict(self) -> dict:
        return asdict(self)


class OfflineCache:
    FORMAT = "dartvision-trainer-cache/1"
    SUBDIRS = {"board-image": "images", "board-alpha": "images",
               "dataset": "datasets", "calibration": "calibrations"}

    def __init__(self, root: str | Path):
        self.root = Path(root)
        for sub in set(self.SUBDIRS.values()):
            (self.root / sub).mkdir(parents=True, exist_ok=True)
        self.index_path = self.root / "cache-index.json"
        self._index: dict = self._load_index()

    def _load_index(self) -> dict:
        if self.index_path.exists():
            return json.loads(self.index_path.read_text(encoding="utf-8"))
        return {"format": self.FORMAT, "entries": []}

    def _save_index(self) -> None:
        self.index_path.write_text(
            json.dumps(self._index, indent=2, sort_keys=True), encoding="utf-8")

    def _dir(self, kind: str) -> Path:
        return self.root / self.SUBDIRS[kind]

    def put_file(self, kind: str, src: Path, name: str | None = None) -> CacheEntry:
        src = Path(src)
        dest = self._dir(kind) / (name or src.name)
        shutil.copy2(src, dest)
        return self._register(kind, dest)

    def put_bytes(self, kind: str, data: bytes, name: str) -> CacheEntry:
        dest = self._dir(kind) / name
        dest.write_bytes(data)
        return self._register(kind, dest)

    def _register(self, kind: str, dest: Path) -> CacheEntry:
        entry = CacheEntry(kind=kind, name=dest.name, sha256=sha256_file(dest),
                           created_at=datetime.now(timezone.utc).isoformat(),
                           path=str(dest))
        self._index["entries"].append(entry.as_dict())
        self._save_index()
        return entry

    def entries(self, kind: str | None = None) -> list[dict]:
        items = self._index["entries"]
        if kind:
            items = [e for e in items if e["kind"] == kind]
        return items

    def find_by_sha(self, sha: str) -> dict | None:
        for e in self._index["entries"]:
            if e["sha256"] == sha:
                return e
        return None

    def verify(self) -> dict:
        ok = bad = missing = 0
        for e in self._index["entries"]:
            p = Path(e["path"])
            if not p.exists():
                missing += 1
            elif sha256_file(p) == e["sha256"]:
                ok += 1
            else:
                bad += 1
        return {"ok": ok, "bad": bad, "missing": missing}

    def clear(self, kind: str | None = None) -> int:
        keep, removed = [], 0
        for e in self._index["entries"]:
            if kind is None or e["kind"] == kind:
                p = Path(e["path"])
                if p.exists():
                    p.unlink()
                removed += 1
            else:
                keep.append(e)
        self._index["entries"] = keep
        self._save_index()
        return removed
