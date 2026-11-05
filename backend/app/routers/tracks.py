from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import releases, storage
from ..db import get_session
from ..models import BatchStatus, Track, TrackStatus, utcnow
from ..schemas import TrackOut, TrackPatch

router = APIRouter(tags=["tracks"])


def track_out(t: Track) -> TrackOut:
    out = TrackOut.model_validate(t)
    out.artist_name = t.artist.name
    return out


def _get(session: Session, track_id: int) -> Track:
    t = session.get(Track, track_id)
    if not t:
        raise HTTPException(404, "Brano non trovato")
    return t


@router.get("/tracks", response_model=list[TrackOut])
def list_tracks(
    status: str | None = None,
    artist_id: int | None = None,
    batch_id: int | None = None,
    auto_rejected: bool | None = None,
    limit: int = 200,
    session: Session = Depends(get_session),
):
    q = select(Track).order_by(Track.id)
    if status:
        q = q.where(Track.status.in_(status.split(",")))
    if artist_id:
        q = q.where(Track.artist_id == artist_id)
    if batch_id:
        q = q.where(Track.batch_id == batch_id)
    if auto_rejected is not None:
        q = q.where(Track.auto_rejected == auto_rejected)
    return [track_out(t) for t in session.scalars(q.limit(min(limit, 500)))]


@router.patch("/tracks/{track_id}", response_model=TrackOut)
def edit_track(track_id: int, body: TrackPatch, session: Session = Depends(get_session)):
    t = _get(session, track_id)
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is not None:
            setattr(t, k, v.strip())
    session.commit()
    return track_out(t)


@router.post("/tracks/{track_id}/approve", response_model=TrackOut)
def approve(track_id: int, session: Session = Depends(get_session)):
    t = _get(session, track_id)
    if t.status == TrackStatus.APPROVED:
        return track_out(t)
    if t.status not in (TrackStatus.AWAITING_REVIEW, TrackStatus.REJECTED) or not t.qc_passed or not t.master_path:
        raise HTTPException(409, "Solo i brani che hanno superato i controlli tecnici possono essere approvati.")
    t.status, t.reviewed_at = TrackStatus.APPROVED, utcnow()
    releases.attach_track(session, t)
    session.commit()
    return track_out(t)


@router.post("/tracks/{track_id}/reject", response_model=TrackOut)
def reject(track_id: int, session: Session = Depends(get_session)):
    t = _get(session, track_id)
    if t.status not in (TrackStatus.AWAITING_REVIEW, TrackStatus.APPROVED):
        raise HTTPException(409, f"Un brano in stato '{t.status}' non puo essere scartato.")
    if t.release and t.release.status != "draft":
        raise HTTPException(409, "Il brano fa parte di una release gia esportata.")
    releases.detach_track(session, t)
    t.status, t.reviewed_at = TrackStatus.REJECTED, utcnow()
    session.commit()
    return track_out(t)


@router.post("/tracks/{track_id}/restore", response_model=TrackOut)
def restore(track_id: int, session: Session = Depends(get_session)):
    """Bring a rejected track back to the review queue (only if it passed technical QC)."""
    t = _get(session, track_id)
    if t.status != TrackStatus.REJECTED or not t.qc_passed:
        raise HTTPException(409, "Solo i brani scartati a mano si possono ripristinare; quelli bocciati dal QC no.")
    t.status, t.reviewed_at = TrackStatus.AWAITING_REVIEW, None
    session.commit()
    return track_out(t)


@router.post("/tracks/{track_id}/retry", response_model=TrackOut)
def retry(track_id: int, session: Session = Depends(get_session)):
    t = _get(session, track_id)
    if t.status != TrackStatus.FAILED:
        raise HTTPException(409, "Solo i brani falliti si possono ritentare.")
    if t.batch.status == BatchStatus.CANCELLED:
        raise HTTPException(409, "Il batch e' stato annullato.")
    t.status, t.attempts, t.error, t.retry_at = TrackStatus.QUEUED, 0, None, None
    session.commit()
    return track_out(t)


@router.post("/tracks/{track_id}/reprocess", response_model=TrackOut)
def reprocess(track_id: int, session: Session = Depends(get_session)):
    """Re-run processing/QC on the stored original (no regeneration)."""
    t = _get(session, track_id)
    if not t.original_path or not storage.safe_path(t.original_path).exists():
        raise HTTPException(409, "File originale non disponibile.")
    if t.status in (TrackStatus.APPROVED,) and t.release and t.release.status != "draft":
        raise HTTPException(409, "Brano in una release gia esportata.")
    releases.detach_track(session, t)
    t.status, t.attempts, t.error, t.retry_at, t.auto_rejected = TrackStatus.QUEUED, 0, None, None, False
    session.commit()
    return track_out(t)


@router.get("/tracks/{track_id}/audio")
def audio_file(track_id: int, original: bool = False, session: Session = Depends(get_session)):
    t = _get(session, track_id)
    rel = t.original_path if original or not t.master_path else t.master_path
    if not rel:
        raise HTTPException(404, "Audio non ancora disponibile")
    try:
        path = storage.safe_path(rel)
    except ValueError:
        raise HTTPException(403, "Percorso non consentito") from None
    if not path.exists():
        raise HTTPException(404, "File audio mancante")
    return FileResponse(path)
