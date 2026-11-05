"""Release management: auto-draft per artist, validation, distributor-ready ZIP export."""
from __future__ import annotations

import csv
import io
import json
import re
import tempfile
import zipfile
from pathlib import Path

import soundfile as sf
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import storage
from .config import get_settings
from .metadata import get_metadata_provider, suggest_order
from .models import Release, ReleaseStatus, Track, utcnow
from .services import ServiceError

ALLOWED_ARTWORK = {"JPEG": ".jpg", "PNG": ".png"}


def release_type(n: int) -> str:
    s = get_settings()
    if n <= s.single_max_tracks:
        return "single"
    return "ep" if n <= s.ep_max_tracks else "album"


# ---- draft handling ------------------------------------------------------------------------
def draft_for(session: Session, artist_id: int) -> Release | None:
    return session.execute(
        select(Release).where(Release.artist_id == artist_id, Release.status == ReleaseStatus.DRAFT).order_by(Release.id.desc())
    ).scalars().first()


def attach_track(session: Session, track: Track) -> Release:
    rel = draft_for(session, track.artist_id)
    if rel is None:
        taken = set(session.execute(select(Release.title).where(Release.artist_id == track.artist_id)).scalars())
        meta = get_metadata_provider().release(
            artist=track.artist.name, identity=track.artist.identity, genre=track.genre, taken=taken, seed=track.id
        )
        rel = Release(
            artist_id=track.artist_id, title=meta.title, description=meta.description, genre=track.genre,
            ai_disclosure=track.artist.ai_disclosure,
        )
        session.add(rel)
        session.flush()
    track.release_id = rel.id
    track.position = len(rel.tracks) + 1
    session.flush()
    session.refresh(rel)
    return rel


def detach_track(session: Session, track: Track) -> None:
    rel = track.release
    track.release_id, track.position = None, 0
    session.flush()
    if rel is None:
        return
    session.refresh(rel)
    for i, t in enumerate(sorted(rel.tracks, key=lambda x: x.position), start=1):
        t.position = i
    if not rel.tracks and rel.status == ReleaseStatus.DRAFT and not rel.artwork_path:
        session.delete(rel)


def reorder(session: Session, rel: Release, track_ids: list[int]) -> None:
    if sorted(track_ids) != sorted(t.id for t in rel.tracks):
        raise ServiceError("L'elenco dei brani non corrisponde alla release.")
    by_id = {t.id: t for t in rel.tracks}
    for pos, tid in enumerate(track_ids, start=1):
        by_id[tid].position = pos


def apply_suggested_order(session: Session, rel: Release) -> None:
    ordered = suggest_order(list(rel.tracks), rel.artist.processing_profile)
    for pos, t in enumerate(ordered, start=1):
        t.position = pos


# ---- artwork -------------------------------------------------------------------------------
def inspect_artwork(path: Path) -> dict:
    try:
        with Image.open(path) as im:
            im.verify()
        with Image.open(path) as im:
            return {"format": im.format, "width": im.width, "height": im.height}
    except (UnidentifiedImageError, OSError) as exc:
        raise ServiceError("File artwork non valido o corrotto.") from exc


def save_artwork(session: Session, rel: Release, filename: str, content: bytes) -> dict:
    if len(content) > 25 * 1024 * 1024:
        raise ServiceError("Artwork troppo grande (max 25 MB).")
    with tempfile.NamedTemporaryFile(delete=False, suffix=".bin") as tmp:
        tmp.write(content)
        tmp_path = Path(tmp.name)
    try:
        info = inspect_artwork(tmp_path)
        if info["format"] not in ALLOWED_ARTWORK:
            raise ServiceError("L'artwork deve essere JPG o PNG.")
        dest_dir = storage.ensure_dir(storage.release_dir(rel.artist, rel))
        for old in dest_dir.glob("artwork.*"):
            old.unlink()
        dest = dest_dir / f"artwork{ALLOWED_ARTWORK[info['format']]}"
        info = {**info, "cropped": False, "original_width": info["width"], "original_height": info["height"]}
        with Image.open(tmp_path) as im:
            fixed = ImageOps.exif_transpose(im)  # honour camera rotation
            rotated = fixed.size != im.size or im.getexif().get(0x0112, 1) != 1
            if fixed.width != fixed.height or rotated:
                side = min(fixed.size)  # autocrop: centred square
                left, top = (fixed.width - side) // 2, (fixed.height - side) // 2
                square = fixed.crop((left, top, left + side, top + side))
                if info["format"] == "JPEG":
                    square.convert("RGB").save(dest, "JPEG", quality=95, subsampling=0)
                else:
                    square.save(dest, "PNG")
                info.update(width=side, height=side, cropped=fixed.width != fixed.height)
            else:
                dest.write_bytes(content)  # already square: keep the file untouched
        rel.artwork_path = storage.to_rel(dest)
        return info
    finally:
        tmp_path.unlink(missing_ok=True)


# ---- validation ----------------------------------------------------------------------------
def validate(rel: Release) -> dict:
    s = get_settings()
    errors: list[str] = []
    warnings: list[str] = []
    tracks = sorted(rel.tracks, key=lambda t: t.position)

    if not tracks:
        errors.append("La release non contiene brani approvati.")
    for t in tracks:
        if not t.title.strip():
            errors.append(f"Brano #{t.position}: titolo mancante.")
        if not (t.master_path and storage.safe_path(t.master_path).exists()):
            errors.append(f"Brano '{t.title or t.id}': file master mancante (riprocessa il brano).")
    if not rel.title.strip():
        errors.append("Titolo della release mancante.")
    if not rel.ai_disclosure.strip():
        errors.append("Dichiarazione di uso dell'AI mancante (richiesta dai distributori).")
    art = None
    if not rel.artwork_path or not storage.safe_path(rel.artwork_path).exists():
        errors.append("Artwork mancante: trascinalo qui sopra.")
    else:
        art = inspect_artwork(storage.safe_path(rel.artwork_path))
        if art["width"] != art["height"]:
            errors.append(f"L'artwork deve essere quadrato (ora {art['width']}x{art['height']}).")
        side = min(art["width"], art["height"])
        if side < s.artwork_min_px:
            errors.append(f"L'artwork e' troppo piccolo: almeno {s.artwork_min_px}x{s.artwork_min_px} px (ora {art['width']}x{art['height']}).")
        elif side < s.artwork_target_px:
            warnings.append(
                f"Artwork {side} px: all'export verra ingrandito a {s.artwork_target_px}x{s.artwork_target_px} "
                "(richiesto da molti distributori). La nitidezza resta quella dell'originale."
            )
    if not rel.release_date:
        warnings.append("Nessuna data di uscita: la sceglierai dal distributore.")
    if len({t.title.lower() for t in tracks}) != len(tracks):
        warnings.append("Ci sono brani con lo stesso titolo.")
    return {
        "ok": not errors,
        "errors": errors,
        "warnings": warnings,
        "type": release_type(len(tracks)),
        "artwork": art,
    }


# ---- export --------------------------------------------------------------------------------
def _safe_name(text: str) -> str:
    return re.sub(r'[\\/:*?"<>|]+', "", text).strip() or "untitled"


def export_package(session: Session, rel: Release) -> Path:
    check = validate(rel)
    if not check["ok"]:
        raise ServiceError("La release non e' valida: " + " ".join(check["errors"]))
    tracks = sorted(rel.tracks, key=lambda t: t.position)
    artist = rel.artist
    rtype = check["type"]
    export_dir = storage.ensure_dir(f"{storage.release_dir(artist, rel)}/export")
    stem = f"{_safe_name(artist.name)} - {_safe_name(rel.title)}"
    zip_path = export_dir / f"{stem}.zip"

    rows = []
    for t in tracks:
        rows.append({
            "track_number": t.position, "title": t.title, "artist": artist.name, "album": rel.title,
            "release_type": rtype, "genre": t.genre or rel.genre, "subgenre": t.subgenre,
            "duration_seconds": round(t.duration_s or 0), "description": t.description,
            "language": "instrumental", "explicit": "no", "isrc": "", "ai_disclosure": rel.ai_disclosure,
            "file": f"audio/{t.position:02d} - {_safe_name(t.title)}.wav",
        })
    csv_buf = io.StringIO()
    writer = csv.DictWriter(csv_buf, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)

    release_json = {
        "title": rel.title, "artist": artist.name, "type": rtype, "description": rel.description,
        "genre": rel.genre, "release_date": rel.release_date, "ai_disclosure": rel.ai_disclosure,
        "tracks": [{k: r[k] for k in ("track_number", "title", "duration_seconds", "file")} for r in rows],
        "exported_at": utcnow().isoformat(timespec="seconds"),
    }
    tracklist = "\n".join(f"{r['track_number']:02d}. {r['title']} ({r['duration_seconds'] // 60}:{r['duration_seconds'] % 60:02d})" for r in rows)
    total = sum(r["duration_seconds"] for r in rows)
    info_md = f"""# {rel.title}
**Artist:** {artist.name}
**Type:** {rtype.upper()}
**Genre:** {rel.genre or '-'}
**Release date:** {rel.release_date or 'to be chosen at the distributor'}
**Total length:** {total // 60}:{total % 60:02d}

{rel.description}

## Tracklist
{tracklist}

## AI disclosure
{rel.ai_disclosure}

## Upload checklist (manual)
- [ ] Audio: WAV 16-bit / 44.1 kHz stereo (in `audio/`)
- [ ] Cover art: square, at least {get_settings().artwork_target_px}x{get_settings().artwork_target_px} px (in `artwork/`)
- [ ] Declare AI usage if the distributor asks (use the text above); ISRC/UPC are assigned by the distributor
- [ ] Mark every track as instrumental, not explicit
- [ ] Check the distributor's current AI-content policy before submitting
"""
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(zip_path, "w") as z:
        for t, r in zip(tracks, rows):
            wav = Path(tmp) / f"{t.id}.wav"
            data, sr = sf.read(storage.safe_path(t.master_path), dtype="float32")
            sf.write(wav, data, sr, subtype="PCM_16")
            z.write(wav, r["file"], compress_type=zipfile.ZIP_STORED)
        art = storage.safe_path(rel.artwork_path)
        target = get_settings().artwork_target_px
        with Image.open(art) as im:
            if min(im.size) < target:  # enlarge so the delivered cover meets distributor size rules
                cover = Path(tmp) / "cover.jpg"
                im.convert("RGB").resize((target, target), Image.Resampling.LANCZOS).save(cover, "JPEG", quality=95, subsampling=0)
                z.write(cover, "artwork/cover.jpg", compress_type=zipfile.ZIP_STORED)
            else:
                z.write(art, f"artwork/cover{art.suffix}", compress_type=zipfile.ZIP_STORED)
        z.writestr("metadata/tracks.csv", csv_buf.getvalue(), compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("metadata/release.json", json.dumps(release_json, indent=2, ensure_ascii=False), compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("tracklist.txt", tracklist + "\n", compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("RELEASE_INFO.md", info_md, compress_type=zipfile.ZIP_DEFLATED)

    with zipfile.ZipFile(zip_path) as z:  # validate the package we just wrote
        if z.testzip() is not None:
            zip_path.unlink(missing_ok=True)
            raise ServiceError("Pacchetto corrotto, riprova.")
    rel.export_path = storage.to_rel(zip_path)
    rel.exported_at = utcnow()
    rel.status = ReleaseStatus.EXPORTED
    return zip_path
