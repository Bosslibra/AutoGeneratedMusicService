"""Pydantic schemas (input validation + API documentation)."""
from __future__ import annotations

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Date = Annotated[str, StringConstraints(pattern=r"^\d{4}-\d{2}-\d{2}$")]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---- presets / artists ---------------------------------------------------------------------
class PresetIn(BaseModel):
    name: Name
    is_default: bool = False
    provider: str = ""
    genre: str = Field("", max_length=120)
    subgenre: str = Field("", max_length=120)
    mood: str = Field("", max_length=120)
    tempo: int | None = Field(None, ge=30, le=300)
    duration_s: int = Field(120, ge=10, le=600)
    instrumentation: str = Field("", max_length=240)
    energy: int = Field(3, ge=1, le=5)
    complexity: int = Field(3, ge=1, le=5)
    negative_prompt: str = Field("", max_length=1000)
    quantity: int = Field(10, ge=1, le=100)


class PresetOut(PresetIn, ORM):
    id: int
    artist_id: int


class ArtistIn(BaseModel):
    name: Name
    description: str = Field("", max_length=2000)
    genres: list[str] = Field(default_factory=list, max_length=20)
    identity: str = Field("", max_length=2000)
    prompt_template: str = Field("{genre}, {mood}, {instrumentation}, {tempo}, instrumental, no vocals", max_length=1000)
    processing_profile: str = "default"
    release_strategy: str = Field("", max_length=2000)
    release_target: int = Field(5, ge=1, le=30)
    weekly_cap: int = Field(20, ge=1, le=500)
    ai_disclosure: str = Field("", max_length=1000)


class ArtistPatch(BaseModel):
    name: Name | None = None
    description: str | None = Field(None, max_length=2000)
    genres: list[str] | None = None
    identity: str | None = Field(None, max_length=2000)
    prompt_template: str | None = Field(None, max_length=1000)
    processing_profile: str | None = None
    release_strategy: str | None = Field(None, max_length=2000)
    release_target: int | None = Field(None, ge=1, le=30)
    weekly_cap: int | None = Field(None, ge=1, le=500)
    ai_disclosure: str | None = Field(None, max_length=1000)


class ArtistOut(ORM):
    id: int
    name: str
    description: str
    genres: list[str]
    identity: str
    prompt_template: str
    processing_profile: str
    release_strategy: str
    release_target: int
    weekly_cap: int
    ai_disclosure: str
    presets: list[PresetOut]
    weekly_used: int = 0
    counts: dict[str, int] = {}


class GenerateIn(BaseModel):
    preset_id: int | None = None
    quantity: int | None = Field(None, ge=1, le=100)


# ---- batches / tracks ----------------------------------------------------------------------
class BatchOut(ORM):
    id: int
    artist_id: int
    artist_name: str = ""
    name: str
    quantity: int
    status: str
    created_at: datetime
    finished_at: datetime | None
    progress: dict[str, int] = {}


class TrackOut(ORM):
    id: int
    batch_id: int
    artist_id: int
    artist_name: str = ""
    status: str
    provider: str
    title: str
    description: str
    genre: str
    subgenre: str
    duration_s: float | None
    prompt: str
    seed: int | None
    qc: dict
    qc_passed: bool | None
    auto_rejected: bool
    similarity: float | None
    history: list
    error: str | None
    attempts: int
    release_id: int | None
    created_at: datetime


class TrackPatch(BaseModel):
    title: str | None = Field(None, max_length=200)
    description: str | None = Field(None, max_length=2000)


# ---- releases ------------------------------------------------------------------------------
class ReleasePatch(BaseModel):
    title: str | None = Field(None, max_length=200)
    description: str | None = Field(None, max_length=3000)
    genre: str | None = Field(None, max_length=120)
    release_date: Date | None = None
    ai_disclosure: str | None = Field(None, max_length=1000)


class OrderIn(BaseModel):
    track_ids: list[int]


class PublishedIn(BaseModel):
    distributor: str = Field("", max_length=80)
    published_at: Date | None = None
    distributor_cost: float = Field(0.0, ge=0)
