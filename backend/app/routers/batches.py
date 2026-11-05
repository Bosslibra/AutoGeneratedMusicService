from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import services
from ..db import get_session
from ..models import Batch, Track
from ..schemas import BatchOut

router = APIRouter(tags=["batches"])


def batch_out(session: Session, b: Batch) -> BatchOut:
    out = BatchOut.model_validate(b)
    out.artist_name = b.artist.name
    rows = session.execute(select(Track.status, func.count()).where(Track.batch_id == b.id).group_by(Track.status)).all()
    out.progress = {status: n for status, n in rows}
    return out


@router.get("/batches", response_model=list[BatchOut])
def list_batches(limit: int = 20, session: Session = Depends(get_session)):
    rows = session.scalars(select(Batch).order_by(Batch.id.desc()).limit(min(limit, 100)))
    return [batch_out(session, b) for b in rows]


@router.post("/batches/{batch_id}/{action}", response_model=BatchOut)
def batch_action(batch_id: int, action: str, session: Session = Depends(get_session)):
    b = session.get(Batch, batch_id)
    if not b:
        raise HTTPException(404, "Batch non trovato")
    try:
        services.set_batch_status(session, b, action)
    except services.ServiceError as exc:
        raise HTTPException(409, str(exc)) from None
    return batch_out(session, b)
