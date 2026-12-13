"""Media file identity: sha256 per file, per frame for carousels (read-only)."""
from __future__ import annotations

import hashlib
from functools import lru_cache
from pathlib import Path
from typing import Optional

from config.settings import dataset_dir


@lru_cache(maxsize=None)
def sha256_of(rel_path: str, root: Optional[str] = None) -> Optional[str]:
    """sha256 of one media file, or None if it is missing (validate_data reports missing files)."""
    base = Path(root) if root else dataset_dir()
    p = (base / rel_path).resolve()
    if base.resolve() not in p.parents:
        raise ValueError(f"media path escapes the dataset dir: {rel_path}")
    if not p.is_file():
        return None
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def ad_media_hashes(media_paths: tuple[str, ...], root: Optional[str] = None) -> tuple[Optional[str], ...]:
    """One hash per frame, in carousel order; () for an ad with no media."""
    return tuple(sha256_of(p, root) for p in media_paths)
