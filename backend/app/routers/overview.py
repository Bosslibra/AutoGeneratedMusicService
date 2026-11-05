"""Home ("what should I do now") and settings/status endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import audio
from ..config import get_settings
from ..db import get_session
from ..models import Artist, Batch, BatchStatus, Release, ReleaseStatus, Track, TrackStatus
from ..providers import get_provider, list_providers
from ..providers.base import ProviderError
from ..releases import validate
from .batches import batch_out

router = APIRouter(tags=["overview"])


@router.get("/health")
def health(session: Session = Depends(get_session)):
    session.execute(select(1))
    return {"status": "ok"}


@router.get("/home")
def home(session: Session = Depends(get_session)):
    counts = dict(session.execute(select(Track.status, func.count()).group_by(Track.status)).all())
    total = sum(counts.values())
    approved, rejected = counts.get("approved", 0), counts.get("rejected", 0)
    review = counts.get("awaiting_review", 0)
    releases = list(session.scalars(select(Release)))
    drafts = [r for r in releases if r.status == ReleaseStatus.DRAFT and r.tracks]
    ready = [r for r in drafts if validate(r)["ok"]]

    actions = []
    if review:
        actions.append({"kind": "review", "label": f"Revisiona {review} brani", "count": review, "page": "review"})
    for r in drafts:
        if r in ready:
            actions.append({"kind": "export", "label": f"Esporta '{r.title}'", "page": "releases", "release_id": r.id})
        elif r.tracks:
            n = len(r.tracks)
            if not r.artwork_path:
                actions.append({"kind": "artwork", "label": f"Carica l'artwork per '{r.title}' ({n} brani)", "page": "releases", "release_id": r.id})
    failed = counts.get("failed", 0)
    if failed:
        actions.append({"kind": "failed", "label": f"{failed} brani falliti da ritentare", "count": failed, "page": "review"})
    if not session.scalar(select(func.count(Artist.id))):
        actions.insert(0, {"kind": "artist", "label": "Crea il tuo primo artista", "page": "artists"})

    active = session.scalars(
        select(Batch).where(Batch.status.in_([BatchStatus.RUNNING, BatchStatus.PAUSED])).order_by(Batch.id.desc())
    )
    done_decisions = approved + rejected
    return {
        "stats": {
            "generated": total,
            "awaiting_review": review,
            "approved": approved,
            "rejected": rejected,
            "approval_rate": round(approved / done_decisions, 2) if done_decisions else None,
            "releases_prepared": sum(1 for r in releases if r.status in (ReleaseStatus.EXPORTED, ReleaseStatus.PUBLISHED)),
            "releases_published": sum(1 for r in releases if r.status == ReleaseStatus.PUBLISHED),
            "distributor_cost": round(sum(r.distributor_cost for r in releases), 2),
            "generation_cost": 0.0,
        },
        "actions": actions,
        "active_batches": [batch_out(session, b).model_dump(mode="json") for b in active],
        "providers": list_providers(),
        "default_provider": get_settings().default_provider,
    }


@router.get("/settings")
def settings_info():
    s = get_settings()
    return {
        "providers": list_providers(),
        "default_provider": s.default_provider,
        "data_dir": str(s.data_dir),
        "worker": {"enabled": s.worker_enabled, "concurrency": s.worker_concurrency, "max_attempts": s.max_attempts},
        "thresholds": {k: v for k, v in s.model_dump().items() if k.startswith("qc_")},
        "profiles": {k: audio.profile_dict(v) for k, v in audio.PROFILES.items()},
        "artwork_min_px": s.artwork_min_px,
    }
