"""MetadataGenerationProvider abstraction + a zero-cost template implementation.

No LLM / API: titles and descriptions come from word lists and templates, seeded for variety.
An LLM-backed provider (e.g. local Ollama) can be added later by implementing the same interface.
"""
from __future__ import annotations

import random
from abc import ABC, abstractmethod
from dataclasses import dataclass

_ADJ = [
    "Quiet", "Amber", "Slow", "Soft", "Distant", "Gentle", "Hollow", "Velvet", "Pale", "Warm", "Drifting",
    "Silver", "Faded", "Still", "Low", "Misty", "Golden", "Woven", "Lucid", "Paper", "Wandering", "Dim",
]
_NOUN = [
    "Window", "Rain", "Harbor", "Morning", "Lantern", "Field", "Tide", "Garden", "Hours", "Echoes", "Thread",
    "Orchard", "Shore", "Letters", "Kettle", "Horizon", "Moss", "Dusk", "Station", "Blanket", "Meadow", "Fog",
    "Candle", "Stairs", "River", "Pillow", "Clouds", "Cabin",
]
_PATTERNS = ["{adj} {noun}", "{noun} at {time}", "The {adj} {noun}", "{noun} & {noun2}", "{adj} {noun} No. {n}", "After the {noun}"]
_TIME = ["Dawn", "Dusk", "Midnight", "Noon", "Sunrise", "Twilight"]


@dataclass
class TrackMeta:
    title: str
    description: str


@dataclass
class ReleaseMeta:
    title: str
    description: str


class MetadataGenerationProvider(ABC):
    @abstractmethod
    def track(self, *, artist: str, identity: str, genre: str, mood: str, instrumentation: str,
              taken: set[str], seed: int) -> TrackMeta: ...

    @abstractmethod
    def release(self, *, artist: str, identity: str, genre: str, taken: set[str], seed: int) -> ReleaseMeta: ...


class TemplateMetadataProvider(MetadataGenerationProvider):
    def _title(self, rng: random.Random, taken: set[str]) -> str:
        lowered = {t.lower() for t in taken}
        for attempt in range(60):
            title = rng.choice(_PATTERNS).format(
                adj=rng.choice(_ADJ), noun=rng.choice(_NOUN), noun2=rng.choice(_NOUN),
                time=rng.choice(_TIME), n=rng.randint(2, 99),
            )
            if title.lower() not in lowered:
                return title
        return f"Untitled {rng.randint(100, 999)}"

    def track(self, *, artist, identity, genre, mood, instrumentation, taken, seed) -> TrackMeta:
        rng = random.Random(seed)
        parts = [p for p in (mood, genre) if p]
        feel = " ".join(parts) or "instrumental"
        inst = f" featuring {instrumentation}" if instrumentation else ""
        desc = f"An instrumental {feel} piece{inst}, by {artist}."
        if identity:
            desc += f" {identity.strip().rstrip('.')}."
        return TrackMeta(self._title(rng, taken), desc)

    def release(self, *, artist, identity, genre, taken, seed) -> ReleaseMeta:
        rng = random.Random(seed)
        title = self._title(rng, taken)
        desc = f"{title}: a collection of instrumental {genre or 'music'} by {artist}."
        if identity:
            desc += f" {identity.strip().rstrip('.')}."
        return ReleaseMeta(title, desc)


def get_metadata_provider() -> MetadataGenerationProvider:
    return TemplateMetadataProvider()


def suggest_order(tracks: list, profile: str) -> list:
    """Suggested order by energy proxy (RMS). Calm-to-quieter for ambient/sleep, strongest first otherwise."""
    def energy(t) -> float:
        return (t.qc or {}).get("metrics", {}).get("rms_dbfs", -30.0)

    calm = profile in ("ambient", "sleep")
    return sorted(tracks, key=energy, reverse=not calm)
