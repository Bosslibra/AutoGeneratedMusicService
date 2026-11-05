from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import releases as rsvc
from .. import storage, youtube
from ..db import get_session
from ..models import Release, ReleaseStatus
from ..schemas import OrderIn, PublishedIn, ReleasePatch
from ..services import ServiceError

router = APIRouter(tags=["releases"])


def release_out(rel: Release) -> dict:
    tracks = sorted(rel.tracks, key=lambda t: t.position)
    return {
        "id": rel.id,
        "artist_id": rel.artist_id,
        "artist_name": rel.artist.name,
        "title": rel.title,
        "description": rel.description,
        "genre": rel.genre,
        "status": rel.status,
        "release_date": rel.release_date,
        "ai_disclosure": rel.ai_disclosure,
        "has_artwork": bool(rel.artwork_path),
        "exported_at": rel.exported_at,
        "distributor": rel.distributor,
        "distributor_cost": rel.distributor_cost,
        "published_at": rel.published_at,
        "target": rel.artist.release_target,
        "tracks": [
            {"id": t.id, "position": t.position, "title": t.title, "duration_s": t.duration_s, "description": t.description}
            for t in tracks
        ],
        "validation": rsvc.validate(rel),
    }


def _get(session: Session, release_id: int) -> Release:
    rel = session.get(Release, release_id)
    if not rel:
        raise HTTPException(404, "Release non trovata")
    return rel


def _editable(rel: Release) -> None:
    if rel.status != ReleaseStatus.DRAFT:
        raise HTTPException(409, "La release e' gia stata esportata.")


@router.get("/releases")
def list_releases(session: Session = Depends(get_session)):
    rows = session.scalars(select(Release).order_by(Release.id.desc()))
    return [release_out(r) for r in rows]


@router.patch("/releases/{release_id}")
def edit_release(release_id: int, body: ReleasePatch, session: Session = Depends(get_session)):
    rel = _get(session, release_id)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(rel, k, v.strip() if isinstance(v, str) else v)
    session.commit()
    return release_out(rel)


@router.put("/releases/{release_id}/order")
def set_order(release_id: int, body: OrderIn, session: Session = Depends(get_session)):
    rel = _get(session, release_id)
    _editable(rel)
    try:
        rsvc.reorder(session, rel, body.track_ids)
    except ServiceError as exc:
        raise HTTPException(400, str(exc)) from None
    session.commit()
    session.refresh(rel)
    return release_out(rel)


@router.post("/releases/{release_id}/suggest-order")
def suggest_order(release_id: int, session: Session = Depends(get_session)):
    rel = _get(session, release_id)
    _editable(rel)
    rsvc.apply_suggested_order(session, rel)
    session.commit()
    session.refresh(rel)
    return release_out(rel)


@router.post("/releases/{release_id}/artwork")
async def upload_artwork(release_id: int, file: UploadFile, session: Session = Depends(get_session)):
    rel = _get(session, release_id)
    _editable(rel)
    content = await file.read(25 * 1024 * 1024 + 1)
    try:
        info = rsvc.save_artwork(session, rel, file.filename or "artwork", content)
    except ServiceError as exc:
        raise HTTPException(400, str(exc)) from None
    session.commit()
    return {"artwork": info, **release_out(rel)}


@router.get("/releases/{release_id}/artwork")
def get_artwork(release_id: int, session: Session = Depends(get_session)):
    rel = _get(session, release_id)
    if not rel.artwork_path:
        raise HTTPException(404, "Nessun artwork")
    return FileResponse(storage.safe_path(rel.artwork_path))


@router.post("/releases/{release_id}/export")
def export(release_id: int, session: Session = Depends(get_session)):
    rel = _get(session, release_id)
    try:
        rsvc.export_package(session, rel)
    except ServiceError as exc:
        raise HTTPException(400, str(exc)) from None
    session.commit()
    return release_out(rel)


@router.get("/releases/{release_id}/download")
def download(release_id: int, session: Session = Depends(get_session)):
    rel = _get(session, release_id)
    if not rel.export_path:
        raise HTTPException(404, "Pacchetto non ancora esportato")
    path = storage.safe_path(rel.export_path)
    if not path.exists():
        raise HTTPException(404, "File del pacchetto mancante: riesporta la release")
    return FileResponse(path, filename=path.name, media_type="application/zip")


@router.post("/releases/{release_id}/youtube")
def build_youtube(release_id: int, session: Session = Depends(get_session)):
    """Build the YouTube package (video per track + full release video + texts) and return it."""
    rel = _get(session, release_id)
    try:
        path = youtube.export_youtube(session, rel)
    except ServiceError as exc:
        raise HTTPException(400, str(exc)) from None
    return FileResponse(path, filename=path.name, media_type="application/zip")


@router.post("/releases/{release_id}/published")
def mark_published(release_id: int, body: PublishedIn, session: Session = Depends(get_session)):
    rel = _get(session, release_id)
    if rel.status == ReleaseStatus.DRAFT:
        raise HTTPException(409, "Esporta la release prima di segnarla come pubblicata.")
    rel.status = ReleaseStatus.PUBLISHED
    rel.distributor, rel.distributor_cost = body.distributor, body.distributor_cost
    rel.published_at = body.published_at
    session.commit()
    return release_out(rel)
