"""Predictable media layout + path safety.

data/media/artists/<slug>-<id>/batches/<batch_id>/tracks/<track_id>/{original.*, master.flac}
data/media/artists/<slug>-<id>/releases/<release_id>/{artwork.*, export/<file>.zip}

The DB stores paths relative to the media root; everything is resolved through safe_path().
"""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from .config import get_settings
from .models import Artist, Batch, Release, Track


def slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower() or "x"


def media_root() -> Path:
    root = get_settings().media_dir
    root.mkdir(parents=True, exist_ok=True)
    return root.resolve()


def safe_path(rel: str) -> Path:
    """Resolve a DB-stored relative path, refusing anything outside the media root."""
    root = media_root()
    full = (root / rel).resolve()
    if root != full and root not in full.parents:
        raise ValueError(f"Path escapes media root: {rel}")
    return full


def artist_dir(artist: Artist) -> str:
    return f"artists/{slugify(artist.name)}-{artist.id}"


def track_dir(artist: Artist, batch: Batch, track: Track) -> str:
    return f"{artist_dir(artist)}/batches/{batch.id}/tracks/{track.id}"


def release_dir(artist: Artist, release: Release) -> str:
    return f"{artist_dir(artist)}/releases/{release.id}"


def ensure_dir(rel: str) -> Path:
    p = safe_path(rel)
    p.mkdir(parents=True, exist_ok=True)
    return p


def to_rel(path: Path) -> str:
    return path.resolve().relative_to(media_root()).as_posix()
