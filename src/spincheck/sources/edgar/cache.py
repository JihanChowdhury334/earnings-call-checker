"""A local disk cache for SEC responses.

Each URL is stored as two files named by the SHA-256 hash of the URL: the raw body and a
small JSON metadata file (URL, fetch time, content type). Writes are atomic, so a crash
mid-write never leaves a half-written file that looks valid.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit


@dataclass(frozen=True)
class CacheEntry:
    url: str
    fetched_at: datetime  # timezone-aware, UTC
    content_type: str | None
    body: bytes


class DiskCache:
    def __init__(self, root: Path) -> None:
        self.root = root

    def _paths(self, url: str) -> tuple[Path, Path]:
        digest = hashlib.sha256(url.encode()).hexdigest()
        host = urlsplit(url).hostname or "unknown-host"
        folder = self.root / host / digest[:2]
        return folder / f"{digest}.body", folder / f"{digest}.meta.json"

    def get(self, url: str) -> CacheEntry | None:
        body_path, meta_path = self._paths(url)
        if not (body_path.exists() and meta_path.exists()):
            return None
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if meta.get("url") != url:  # hash collision or corruption: treat as a miss
            return None
        return CacheEntry(
            url=url,
            fetched_at=datetime.fromisoformat(meta["fetched_at"]),
            content_type=meta.get("content_type"),
            body=body_path.read_bytes(),
        )

    def put(self, entry: CacheEntry) -> None:
        body_path, meta_path = self._paths(entry.url)
        body_path.parent.mkdir(parents=True, exist_ok=True)
        meta = {
            "url": entry.url,
            "fetched_at": entry.fetched_at.isoformat(),
            "content_type": entry.content_type,
            "size": len(entry.body),
        }
        # Body first, metadata last: an entry only counts once its metadata exists.
        _atomic_write(body_path, entry.body)
        _atomic_write(meta_path, json.dumps(meta, indent=2).encode())


def _atomic_write(path: Path, data: bytes) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
