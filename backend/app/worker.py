"""Lightweight persistent worker: the tracks table IS the queue. No Redis, no Celery."""
from __future__ import annotations

import logging
import threading
from concurrent.futures import Future, ThreadPoolExecutor

from sqlalchemy import select, update

from .config import get_settings
from .db import SessionLocal
from .models import ACTIVE_STATUSES, Batch, BatchStatus, Track, TrackStatus, utcnow
from .pipeline import run_track

log = logging.getLogger("worker")


def recover_interrupted() -> int:
    """After a crash/restart, tracks left mid-stage go back to the queue (stages are idempotent)."""
    with SessionLocal() as s:
        res = s.execute(
            update(Track)
            .where(Track.status.in_([TrackStatus.GENERATING, TrackStatus.GENERATED, TrackStatus.PROCESSING]))
            .values(status=TrackStatus.QUEUED)
        )
        s.commit()
        return res.rowcount or 0


def refresh_batches() -> None:
    with SessionLocal() as s:
        active = {
            bid
            for bid in s.execute(select(Track.batch_id).where(Track.status.in_(ACTIVE_STATUSES)).distinct()).scalars()
        }
        for b in s.execute(select(Batch).where(Batch.status.in_([BatchStatus.RUNNING, BatchStatus.DONE]))).scalars():
            if b.id in active and b.status == BatchStatus.DONE:
                b.status, b.finished_at = BatchStatus.RUNNING, None
            elif b.id not in active and b.status == BatchStatus.RUNNING:
                b.status, b.finished_at = BatchStatus.DONE, utcnow()
        s.commit()


def _claim(limit: int, ignore_backoff: bool = False) -> list[int]:
    """Atomically mark up to `limit` runnable tracks as GENERATING and return their ids."""
    if limit <= 0:
        return []
    with SessionLocal() as s:
        q = (
            select(Track)
            .join(Batch, Batch.id == Track.batch_id)
            .where(Track.status == TrackStatus.QUEUED, Batch.status == BatchStatus.RUNNING)
            .order_by(Track.id)
            .limit(limit)
        )
        if not ignore_backoff:
            q = q.where((Track.retry_at.is_(None)) | (Track.retry_at <= utcnow()))
        tracks = list(s.execute(q).scalars())
        for t in tracks:
            t.status = TrackStatus.GENERATING
        s.commit()
        return [t.id for t in tracks]


def _run(track_id: int) -> None:
    with SessionLocal() as s:
        t = s.get(Track, track_id)
        if t:
            run_track(s, t)


def run_pending(ignore_backoff: bool = True) -> int:
    """Synchronously drain the queue (used by tests / scripts)."""
    done = 0
    while True:
        refresh_batches()
        ids = _claim(1, ignore_backoff)
        if not ids:
            return done
        _run(ids[0])
        done += 1


class Worker:
    def __init__(self) -> None:
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._pool = ThreadPoolExecutor(max_workers=max(1, get_settings().worker_concurrency))
        self._inflight: set[Future] = set()

    def start(self) -> None:
        n = recover_interrupted()
        if n:
            log.info("requeued %d interrupted tracks", n)
        self._thread = threading.Thread(target=self._loop, name="agms-worker", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)
        self._pool.shutdown(wait=False, cancel_futures=True)

    def _loop(self) -> None:
        s = get_settings()
        while not self._stop.is_set():
            try:
                self._inflight = {f for f in self._inflight if not f.done()}
                for tid in _claim(s.worker_concurrency - len(self._inflight)):
                    self._inflight.add(self._pool.submit(_run, tid))
                refresh_batches()
            except Exception:  # noqa: BLE001
                log.exception("worker tick failed")
            self._stop.wait(s.worker_poll_seconds)
