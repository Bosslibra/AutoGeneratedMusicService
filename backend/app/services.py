"""Business operations shared by the API routers."""
from __future__ import annotations

import random
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import get_settings
from .models import (
    Artist,
    Batch,
    BatchStatus,
    Preset,
    Track,
    TrackStatus,
    utcnow,
)
from .prompting import build_prompt
from .providers import get_provider
from .providers.base import ProviderError


class ServiceError(Exception):
    """Business-rule violation with a user-readable message (mapped to HTTP 400/409)."""


def weekly_usage(session: Session, artist_id: int) -> int:
    since = utcnow() - timedelta(days=7)
    return session.scalar(select(func.count(Track.id)).where(Track.artist_id == artist_id, Track.created_at >= since)) or 0


def estimate(session: Session, artist: Artist, preset: Preset | None, quantity: int) -> dict:
    provider_name = (preset.provider if preset else "") or get_settings().default_provider
    avg = session.scalar(
        select(func.avg(Track.gen_seconds)).where(Track.provider == provider_name, Track.gen_seconds.is_not(None))
    )
    status = None
    try:
        status = get_provider(provider_name).describe()
    except ProviderError as exc:
        status = {"name": provider_name, "available": False, "detail": str(exc), "demo": False, "verified": False}
    used = weekly_usage(session, artist.id)
    return {
        "provider": status,
        "seconds_per_track": round(avg, 1) if avg else None,
        "total_seconds": round(avg * quantity) if avg else None,
        "weekly_used": used,
        "weekly_cap": artist.weekly_cap,
        "weekly_remaining": max(0, artist.weekly_cap - used),
        "cost": 0.0,
    }


def create_batch(session: Session, artist: Artist, preset: Preset, quantity: int) -> Batch:
    if quantity < 1 or quantity > 100:
        raise ServiceError("La quantita deve essere tra 1 e 100.")
    used = weekly_usage(session, artist.id)
    if used + quantity > artist.weekly_cap:
        raise ServiceError(
            f"Limite settimanale di {artist.weekly_cap} brani per {artist.name} superato "
            f"({used} gia generati negli ultimi 7 giorni). Il limite evita volumi da spam; modificalo nell'artista."
        )
    provider_name = preset.provider or get_settings().default_provider
    try:
        provider = get_provider(provider_name)
    except ProviderError as exc:
        raise ServiceError(str(exc)) from exc
    st = provider.check()
    if not st.available:
        raise ServiceError(f"Provider '{provider.label}' non disponibile: {st.detail}")

    prompt = build_prompt(artist, preset)
    batch = Batch(
        artist_id=artist.id,
        preset_id=preset.id,
        name=f"{artist.name} - {preset.name} - {utcnow():%d/%m %H:%M}",
        quantity=quantity,
        params={"provider": provider_name, "prompt": prompt, "preset": preset.name},
    )
    session.add(batch)
    session.flush()
    rng = random.SystemRandom()
    for i in range(quantity):
        seed = rng.randrange(1, 2**31 - 1)
        session.add(
            Track(
                batch_id=batch.id,
                artist_id=artist.id,
                index=i,
                provider=provider_name,
                prompt=prompt,
                negative_prompt=preset.negative_prompt,
                seed=seed,
                gen_params={
                    "prompt": prompt,
                    "negative_prompt": preset.negative_prompt,
                    "duration_s": preset.duration_s,
                    "seed": seed,
                    "bpm": preset.tempo,
                    "genre": preset.genre,
                    "subgenre": preset.subgenre,
                    "mood": preset.mood,
                    "instrumentation": preset.instrumentation,
                    "energy": preset.energy,
                    "complexity": preset.complexity,
                },
            )
        )
    session.commit()
    return batch


def set_batch_status(session: Session, batch: Batch, action: str) -> Batch:
    if action == "pause" and batch.status == BatchStatus.RUNNING:
        batch.status = BatchStatus.PAUSED
    elif action == "resume" and batch.status == BatchStatus.PAUSED:
        batch.status = BatchStatus.RUNNING
    elif action == "cancel" and batch.status in (BatchStatus.RUNNING, BatchStatus.PAUSED):
        for t in batch.tracks:
            if t.status == TrackStatus.QUEUED and not t.original_path:
                session.delete(t)  # nothing generated yet, nothing to preserve
        batch.status, batch.finished_at = BatchStatus.CANCELLED, utcnow()
    else:
        raise ServiceError(f"Azione '{action}' non valida per un batch {batch.status}.")
    session.commit()
    return batch
