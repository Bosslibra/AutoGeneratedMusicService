"""SQLAlchemy models. Audio lives on disk; the DB only stores relative paths."""
from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class TrackStatus(StrEnum):
    QUEUED = "queued"
    GENERATING = "generating"
    GENERATED = "generated"
    PROCESSING = "processing"
    AWAITING_REVIEW = "awaiting_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    FAILED = "failed"


ACTIVE_STATUSES = (TrackStatus.QUEUED, TrackStatus.GENERATING, TrackStatus.GENERATED, TrackStatus.PROCESSING)


class BatchStatus(StrEnum):
    RUNNING = "running"
    PAUSED = "paused"
    CANCELLED = "cancelled"
    DONE = "done"


class ReleaseStatus(StrEnum):
    DRAFT = "draft"
    EXPORTED = "exported"
    PUBLISHED = "published"


class Artist(Base):
    __tablename__ = "artists"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    description: Mapped[str] = mapped_column(Text, default="")
    genres: Mapped[list] = mapped_column(JSON, default=list)
    identity: Mapped[str] = mapped_column(Text, default="")  # musical identity, used for metadata
    prompt_template: Mapped[str] = mapped_column(
        Text, default="{genre}, {mood}, {instrumentation}, {tempo}, instrumental, no vocals"
    )
    processing_profile: Mapped[str] = mapped_column(String(40), default="default")
    release_strategy: Mapped[str] = mapped_column(Text, default="")
    release_target: Mapped[int] = mapped_column(Integer, default=5)  # tracks before a release is "full"
    weekly_cap: Mapped[int] = mapped_column(Integer, default=20)  # anti-spam volume limit
    ai_disclosure: Mapped[str] = mapped_column(
        Text, default="Music generated with AI tools (ACE-Step); selected, mastered and curated by a human."
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    presets: Mapped[list[Preset]] = relationship(back_populates="artist", cascade="all, delete-orphan")


class Preset(Base):
    __tablename__ = "presets"

    id: Mapped[int] = mapped_column(primary_key=True)
    artist_id: Mapped[int] = mapped_column(ForeignKey("artists.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(120))
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    provider: Mapped[str] = mapped_column(String(40), default="")  # "" = app default
    genre: Mapped[str] = mapped_column(String(120), default="")
    subgenre: Mapped[str] = mapped_column(String(120), default="")
    mood: Mapped[str] = mapped_column(String(120), default="")
    tempo: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_s: Mapped[int] = mapped_column(Integer, default=120)
    instrumentation: Mapped[str] = mapped_column(String(240), default="")
    energy: Mapped[int] = mapped_column(Integer, default=3)  # 1..5
    complexity: Mapped[int] = mapped_column(Integer, default=3)  # 1..5
    negative_prompt: Mapped[str] = mapped_column(Text, default="")
    quantity: Mapped[int] = mapped_column(Integer, default=10)

    artist: Mapped[Artist] = relationship(back_populates="presets")


class Batch(Base):
    __tablename__ = "batches"

    id: Mapped[int] = mapped_column(primary_key=True)
    artist_id: Mapped[int] = mapped_column(ForeignKey("artists.id"))
    preset_id: Mapped[int | None] = mapped_column(ForeignKey("presets.id", ondelete="SET NULL"), nullable=True)
    name: Mapped[str] = mapped_column(String(200), default="")
    quantity: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default=BatchStatus.RUNNING)
    params: Mapped[dict] = mapped_column(JSON, default=dict)  # snapshot of preset + provider
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    artist: Mapped[Artist] = relationship()
    tracks: Mapped[list[Track]] = relationship(back_populates="batch", cascade="all, delete-orphan")


class Track(Base):
    __tablename__ = "tracks"

    id: Mapped[int] = mapped_column(primary_key=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("batches.id", ondelete="CASCADE"))
    artist_id: Mapped[int] = mapped_column(ForeignKey("artists.id"))
    index: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20), default=TrackStatus.QUEUED, index=True)
    provider: Mapped[str] = mapped_column(String(40))
    prompt: Mapped[str] = mapped_column(Text, default="")
    negative_prompt: Mapped[str] = mapped_column(Text, default="")
    gen_params: Mapped[dict] = mapped_column(JSON, default=dict)  # exact request sent to the provider
    seed: Mapped[int | None] = mapped_column(Integer, nullable=True)
    original_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    master_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    retry_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    gen_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)

    title: Mapped[str] = mapped_column(String(200), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    genre: Mapped[str] = mapped_column(String(120), default="")
    subgenre: Mapped[str] = mapped_column(String(120), default="")
    duration_s: Mapped[float | None] = mapped_column(Float, nullable=True)

    qc: Mapped[dict] = mapped_column(JSON, default=dict)  # quality report
    qc_passed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    auto_rejected: Mapped[bool] = mapped_column(Boolean, default=False)
    similarity: Mapped[float | None] = mapped_column(Float, nullable=True)
    embedding: Mapped[list | None] = mapped_column(JSON, nullable=True)
    history: Mapped[list] = mapped_column(JSON, default=list)  # processing log

    release_id: Mapped[int | None] = mapped_column(ForeignKey("releases.id", ondelete="SET NULL"), nullable=True)
    position: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    batch: Mapped[Batch] = relationship(back_populates="tracks")
    artist: Mapped[Artist] = relationship()
    release: Mapped[Release | None] = relationship(back_populates="tracks")


class Release(Base):
    __tablename__ = "releases"

    id: Mapped[int] = mapped_column(primary_key=True)
    artist_id: Mapped[int] = mapped_column(ForeignKey("artists.id"))
    title: Mapped[str] = mapped_column(String(200), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    genre: Mapped[str] = mapped_column(String(120), default="")
    status: Mapped[str] = mapped_column(String(20), default=ReleaseStatus.DRAFT)
    artwork_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    release_date: Mapped[str | None] = mapped_column(String(10), nullable=True)  # YYYY-MM-DD
    ai_disclosure: Mapped[str] = mapped_column(Text, default="")
    export_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    exported_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    distributor: Mapped[str] = mapped_column(String(80), default="")
    distributor_cost: Mapped[float] = mapped_column(Float, default=0.0)  # manual, optional
    published_at: Mapped[str | None] = mapped_column(String(10), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    artist: Mapped[Artist] = relationship()
    tracks: Mapped[list[Track]] = relationship(back_populates="release", order_by="Track.position")
