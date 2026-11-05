"""YouTube-ready package (manual upload): one video per track + one full-release video.

Videos are a static image (artwork centred on 1920x1080) plus the mastered audio, encoded on CPU with
ffmpeg. No YouTube API / account is involved; the ZIP also contains titles, descriptions, chapters and
tags ready to paste into YouTube Studio.
"""
from __future__ import annotations

import subprocess
import tempfile
import zipfile
from pathlib import Path

from PIL import Image
from sqlalchemy.orm import Session

from . import audio, releases, storage
from .models import Release, Track
from .services import ServiceError

CROSSFADE_S = 2.0
W, H = 1920, 1080


def _ffmpeg(args: list[str]) -> None:
    res = subprocess.run(["ffmpeg", "-y", "-v", "error", *args], capture_output=True)
    if res.returncode != 0:
        raise ServiceError("ffmpeg ha fallito: " + res.stderr.decode(errors="replace")[-300:])


def _frame(artwork: Path, dest: Path) -> None:
    """1920x1080 frame: square artwork centred on black (pre-scaled once, so encoding stays cheap)."""
    with Image.open(artwork) as im:
        im = im.convert("RGB").resize((H, H), Image.Resampling.LANCZOS)  # artwork is validated square
        canvas = Image.new("RGB", (W, H), (0, 0, 0))
        canvas.paste(im, ((W - im.width) // 2, (H - im.height) // 2))
        canvas.save(dest, "JPEG", quality=92)


def _video(frame: Path, audio_file: Path, out: Path) -> None:
    # explicit -t: with a looped still image `-shortest` alone can overrun by the encoder's lookahead
    duration = audio.probe(audio_file)["duration_s"]
    _ffmpeg([
        "-loop", "1", "-framerate", "2", "-i", str(frame), "-i", str(audio_file), "-t", f"{duration:.3f}",
        "-c:v", "libx264", "-tune", "stillimage", "-preset", "veryfast", "-crf", "28", "-pix_fmt", "yuv420p", "-r", "2",
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-movflags", "+faststart", str(out),
    ])


def _concat(files: list[Path], out: Path, xf: float) -> None:
    """Join masters with a short crossfade into one FLAC."""
    if len(files) == 1:
        _ffmpeg(["-i", str(files[0]), "-c:a", "flac", str(out)])
        return
    args: list[str] = []
    for f in files:
        args += ["-i", str(f)]
    chain, prev = [], "[0]"
    for i in range(1, len(files)):
        label = f"[a{i}]"
        chain.append(f"{prev}[{i}]acrossfade=d={xf}:c1=tri:c2=tri{label}")
        prev = label
    _ffmpeg([*args, "-filter_complex", ";".join(chain), "-map", prev, "-c:a", "flac", str(out)])


def _ts(seconds: float) -> str:
    s = int(round(seconds))
    h, m, sec = s // 3600, s % 3600 // 60, s % 60
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


def _tags(rel: Release, tracks: list[Track]) -> list[str]:
    seen: list[str] = []
    for src in [rel.genre, rel.artist.name, "instrumental", *(t.subgenre for t in tracks),
                *(t.gen_params.get("mood", "") for t in tracks), *(t.genre for t in tracks)]:
        for part in str(src).split(","):
            part = part.strip()
            if part and part.lower() not in (s.lower() for s in seen):
                seen.append(part)
    return seen[:15]


def _ai_line(rel: Release) -> str:
    return rel.ai_disclosure.strip()


def build_texts(rel: Release, tracks: list[Track], starts: list[float], names: list[str], full_name: str, total: float) -> str:
    artist = rel.artist.name
    tags = ", ".join(_tags(rel, tracks))
    chapters = "\n".join(f"{_ts(s)} {t.title}" for s, t in zip(starts, tracks))
    parts = [
        "# YouTube - testi pronti da copiare",
        "",
        "Come caricare (YouTube Studio → Crea → Carica video):",
        "1. Carica il file, incolla titolo e descrizione qui sotto, aggiungi i tag.",
        "2. Nella sezione 'Contenuti alterati o sintetici' segui le opzioni attuali di YouTube per i contenuti generati con AI.",
        "3. Il video della release ha già i capitoli nella descrizione (il primo deve restare 0:00).",
        "",
        "---",
        "",
        f"## Video completo: `youtube/{full_name}`",
        "",
        f"**Titolo:** {rel.title} - {artist} (Full {releases.release_type(len(tracks))})",
        "",
        "**Descrizione:**",
        "```",
        rel.description,
        "",
        chapters if len(tracks) > 1 else "",
        "",
        f"Artist: {artist}",
        f"Total length: {_ts(total)}",
        "",
        _ai_line(rel),
        "```",
        f"**Tag:** {tags}",
        "",
        "---",
    ]
    for t, name in zip(tracks, names):
        parts += [
            "",
            f"## Brano {t.position}: `youtube/{name}`",
            "",
            f"**Titolo:** {t.title} - {artist}",
            "",
            "**Descrizione:**",
            "```",
            t.description,
            "",
            f"From the release '{rel.title}' by {artist}.",
            "",
            _ai_line(rel),
            "```",
            f"**Tag:** {tags}",
        ]
    return "\n".join(parts) + "\n"


def export_youtube(session: Session, rel: Release) -> Path:
    check = releases.validate(rel)
    if not check["ok"]:
        raise ServiceError("La release non e' valida: " + " ".join(check["errors"]))
    tracks = sorted(rel.tracks, key=lambda t: t.position)
    masters = [storage.safe_path(t.master_path) for t in tracks]
    durations = [float(t.duration_s or audio.probe(m)["duration_s"]) for t, m in zip(tracks, masters)]
    xf = min(CROSSFADE_S, min(durations) / 4)

    starts, acc = [], 0.0
    for d in durations:
        starts.append(acc)
        acc += d - xf
    total = acc + xf

    out_dir = storage.ensure_dir(f"{storage.release_dir(rel.artist, rel)}/youtube")
    zip_path = out_dir / f"{releases._safe_name(rel.artist.name)} - {releases._safe_name(rel.title)} - YouTube.zip"
    full_name = f"{releases._safe_name(rel.title)} (full release).mp4"
    names = [f"{t.position:02d} - {releases._safe_name(t.title)}.mp4" for t in tracks]

    with tempfile.TemporaryDirectory() as tmp:
        tmpd = Path(tmp)
        frame = tmpd / "frame.jpg"
        _frame(storage.safe_path(rel.artwork_path), frame)
        files: list[tuple[Path, str]] = []
        for m, name in zip(masters, names):
            out = tmpd / name
            _video(frame, m, out)
            files.append((out, name))
        full_audio, full_video = tmpd / "full.flac", tmpd / full_name
        _concat(masters, full_audio, xf)
        _video(frame, full_audio, full_video)
        files.append((full_video, full_name))

        text = build_texts(rel, tracks, starts, names, full_name, total)
        with zipfile.ZipFile(zip_path, "w") as z:
            for path, name in files:
                z.write(path, f"youtube/{name}", compress_type=zipfile.ZIP_STORED)
            z.writestr("youtube/YOUTUBE.md", text, compress_type=zipfile.ZIP_DEFLATED)
    return zip_path
