"""Per-track pipeline: generate -> analyse/master -> QC -> metadata. Every stage is idempotent.

State lives in the Track row, so an interrupted run resumes where it stopped and a track whose
original audio already exists is never regenerated.
"""
from __future__ import annotations

import logging
import time
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import audio, qc, storage
from .config import get_settings
from .metadata import get_metadata_provider
from .models import BatchStatus, Track, TrackStatus, utcnow
from .providers import get_provider
from .providers.base import GenerationRequest, ProviderError

log = logging.getLogger("pipeline")


def _log_step(track: Track, step: str, detail: str = "") -> None:
    track.history = [*track.history, {"ts": utcnow().isoformat(timespec="seconds"), "step": step, "detail": detail}]


def run_track(session: Session, track: Track) -> None:
    """Run (or resume) the pipeline for one track. Never raises; failures are recorded on the row."""
    batch = track.batch
    if batch.status in (BatchStatus.PAUSED, BatchStatus.CANCELLED):
        track.status = TrackStatus.QUEUED
        session.commit()
        return
    try:
        _generate(session, track)
        _process(session, track)
    except ProviderError as exc:
        _handle_failure(session, track, str(exc), retryable=exc.retryable)
    except Exception as exc:  # noqa: BLE001 - recorded, never crashes the worker
        log.exception("track %s failed", track.id, extra={"ctx": {"track": track.id}})
        # corrupt/invalid audio from the provider: drop the original so a retry regenerates it
        track.original_path = None
        _handle_failure(session, track, f"{type(exc).__name__}: {exc}", retryable=True)


def _handle_failure(session: Session, track: Track, message: str, retryable: bool) -> None:
    s = get_settings()
    track.attempts += 1
    track.error = message
    _log_step(track, "error", message)
    if retryable and track.attempts < s.max_attempts:
        track.status = TrackStatus.QUEUED
        track.retry_at = utcnow() + timedelta(seconds=s.retry_backoff_seconds * track.attempts)
    else:
        track.status = TrackStatus.FAILED
    session.commit()
    log.warning("track %s: %s -> %s", track.id, message, track.status, extra={"ctx": {"track": track.id}})


def _generate(session: Session, track: Track) -> None:
    if track.original_path and storage.safe_path(track.original_path).exists():
        return  # idempotent: never regenerate completed work
    track.status = TrackStatus.GENERATING
    session.commit()
    provider = get_provider(track.provider)
    req = GenerationRequest(**track.gen_params)
    dest = storage.ensure_dir(storage.track_dir(track.artist, track.batch, track))
    started = time.monotonic()
    result = provider.generate(req, dest)
    track.gen_seconds = round(time.monotonic() - started, 1)
    track.original_path = storage.to_rel(result.path)
    track.seed = result.seed if result.seed is not None else req.seed
    track.status = TrackStatus.GENERATED
    track.error = None
    _log_step(track, "generated", f"{provider.name} in {track.gen_seconds}s")
    session.commit()


def _process(session: Session, track: Track) -> None:
    s = get_settings()
    track.status = TrackStatus.PROCESSING
    session.commit()

    original = storage.safe_path(track.original_path)
    info = audio.probe(original)
    data = audio.decode(original)
    metrics = audio.analyze(data)
    emb = audio.embedding(data)

    others = session.execute(
        select(Track.embedding).where(Track.id != track.id, Track.embedding.is_not(None), Track.status != TrackStatus.FAILED)
    ).scalars()
    sim = max((audio.similarity(emb, o) for o in others), default=None)

    verdict = qc.evaluate(info, metrics, sim, s)
    profile = audio.get_profile(track.artist.processing_profile)
    report = {
        **verdict,
        "info": info,
        "metrics": metrics,
        "profile": audio.profile_dict(profile),
        "thresholds": {k: v for k, v in s.model_dump().items() if k.startswith("qc_")},
    }

    track.embedding, track.similarity, track.duration_s = emb, sim, info["duration_s"]
    _log_step(track, "analysed", f"{info['codec']} {info['sample_rate']}Hz, {metrics['lufs']} LUFS, peak {metrics['peak_dbfs']} dBFS")

    if verdict["passed"]:
        mastered, steps = audio.master(data, profile)
        master_path = storage.safe_path(track.original_path).with_name("master.flac")
        audio.write_master(master_path, mastered)
        track.master_path = storage.to_rel(master_path)
        report["master_metrics"] = audio.analyze(mastered)
        report["mastering_log"] = steps
        _log_step(track, "mastered", f"profilo {profile.name}: " + "; ".join(steps))
        _assign_metadata(session, track)
        track.status = TrackStatus.AWAITING_REVIEW
        track.auto_rejected = False
    else:
        track.master_path = None
        track.status = TrackStatus.REJECTED
        track.auto_rejected = True
        _log_step(track, "qc_rejected", "; ".join(verdict["failures"]))

    track.qc, track.qc_passed, track.error = report, verdict["passed"], None
    session.commit()


def _assign_metadata(session: Session, track: Track) -> None:
    if track.title:
        return  # keep user edits / previous metadata on reprocess
    taken = set(session.execute(select(Track.title).where(Track.artist_id == track.artist_id, Track.title != "")).scalars())
    p = track.gen_params
    meta = get_metadata_provider().track(
        artist=track.artist.name, identity=track.artist.identity, genre=p.get("genre", ""),
        mood=p.get("mood", ""), instrumentation=p.get("instrumentation", ""), taken=taken, seed=track.id,
    )
    track.title, track.description = meta.title, meta.description
    track.genre, track.subgenre = p.get("genre", ""), p.get("subgenre", "")
    _log_step(track, "metadata", meta.title)
