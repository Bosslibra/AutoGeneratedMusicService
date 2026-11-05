from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import audio, services
from ..db import get_session
from ..models import Artist, Batch, Preset, Track
from ..schemas import ArtistIn, ArtistOut, ArtistPatch, BatchOut, GenerateIn, PresetIn, PresetOut
from .batches import batch_out

router = APIRouter(tags=["artists"])


def _artist_out(session: Session, a: Artist) -> ArtistOut:
    out = ArtistOut.model_validate(a)
    out.weekly_used = services.weekly_usage(session, a.id)
    rows = session.execute(select(Track.status, func.count()).where(Track.artist_id == a.id).group_by(Track.status)).all()
    out.counts = {status: n for status, n in rows}
    return out


def _get(session: Session, artist_id: int) -> Artist:
    a = session.get(Artist, artist_id)
    if not a:
        raise HTTPException(404, "Artista non trovato")
    return a


def _check_profile(name: str | None) -> None:
    if name and name not in audio.PROFILES:
        raise HTTPException(422, f"Profilo audio sconosciuto. Validi: {', '.join(audio.PROFILES)}")


@router.get("/artists", response_model=list[ArtistOut])
def list_artists(session: Session = Depends(get_session)):
    return [_artist_out(session, a) for a in session.scalars(select(Artist).order_by(Artist.name))]


@router.post("/artists", response_model=ArtistOut, status_code=201)
def create_artist(body: ArtistIn, session: Session = Depends(get_session)):
    _check_profile(body.processing_profile)
    data = body.model_dump()
    data["ai_disclosure"] = data["ai_disclosure"] or Artist.ai_disclosure.default.arg
    a = Artist(**data)
    a.presets.append(Preset(name="Predefinito", is_default=True, genre=(body.genres[0] if body.genres else "")))
    session.add(a)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, "Esiste gia un artista con questo nome") from None
    return _artist_out(session, a)


@router.patch("/artists/{artist_id}", response_model=ArtistOut)
def update_artist(artist_id: int, body: ArtistPatch, session: Session = Depends(get_session)):
    a = _get(session, artist_id)
    _check_profile(body.processing_profile)
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is not None:
            setattr(a, k, v)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, "Esiste gia un artista con questo nome") from None
    return _artist_out(session, a)


# ---- presets -------------------------------------------------------------------------------
def _single_default(session: Session, artist: Artist, keep: Preset) -> None:
    if keep.is_default:
        for p in artist.presets:
            if p.id != keep.id:
                p.is_default = False


@router.post("/artists/{artist_id}/presets", response_model=PresetOut, status_code=201)
def create_preset(artist_id: int, body: PresetIn, session: Session = Depends(get_session)):
    a = _get(session, artist_id)
    p = Preset(artist_id=a.id, **body.model_dump())
    if not a.presets:
        p.is_default = True
    session.add(p)
    session.flush()
    _single_default(session, a, p)
    session.commit()
    return p


@router.put("/presets/{preset_id}", response_model=PresetOut)
def update_preset(preset_id: int, body: PresetIn, session: Session = Depends(get_session)):
    p = session.get(Preset, preset_id)
    if not p:
        raise HTTPException(404, "Preset non trovato")
    for k, v in body.model_dump().items():
        setattr(p, k, v)
    _single_default(session, p.artist, p)
    session.commit()
    return p


@router.delete("/presets/{preset_id}", status_code=204)
def delete_preset(preset_id: int, session: Session = Depends(get_session)):
    p = session.get(Preset, preset_id)
    if not p:
        raise HTTPException(404, "Preset non trovato")
    if len(p.artist.presets) == 1:
        raise HTTPException(409, "Serve almeno un preset per artista")
    was_default = p.is_default
    artist = p.artist
    session.delete(p)
    session.flush()
    session.refresh(artist)
    if was_default and artist.presets:
        artist.presets[0].is_default = True
    session.commit()


# ---- generation ----------------------------------------------------------------------------
def _pick_preset(a: Artist, preset_id: int | None) -> Preset:
    if preset_id is not None:
        p = next((p for p in a.presets if p.id == preset_id), None)
    else:
        p = next((p for p in a.presets if p.is_default), a.presets[0] if a.presets else None)
    if not p:
        raise HTTPException(404, "Preset non trovato per questo artista")
    return p


@router.get("/artists/{artist_id}/estimate")
def estimate(artist_id: int, quantity: int | None = None, preset_id: int | None = None, session: Session = Depends(get_session)):
    a = _get(session, artist_id)
    p = _pick_preset(a, preset_id)
    q = quantity or p.quantity
    return {"quantity": q, "preset": p.name, **services.estimate(session, a, p, q)}


@router.post("/artists/{artist_id}/generate", response_model=BatchOut, status_code=201)
def generate(artist_id: int, body: GenerateIn, session: Session = Depends(get_session)):
    a = _get(session, artist_id)
    p = _pick_preset(a, body.preset_id)
    try:
        batch = services.create_batch(session, a, p, body.quantity or p.quantity)
    except services.ServiceError as exc:
        raise HTTPException(400, str(exc)) from None
    return batch_out(session, batch)
