"""Builds the provider prompt from an artist template + preset. The exact request is stored per track."""
from __future__ import annotations

from .models import Artist, Preset

_ENERGY = {1: "very calm", 2: "calm", 3: "moderate energy", 4: "energetic", 5: "very energetic"}
_COMPLEX = {1: "minimal, sparse arrangement", 2: "simple arrangement", 3: "", 4: "rich arrangement", 5: "dense, layered arrangement"}


class _Safe(dict):
    def __missing__(self, key: str) -> str:
        return ""


def build_prompt(artist: Artist, preset: Preset) -> str:
    genre = ", ".join(x for x in (preset.genre, preset.subgenre) if x)
    values = _Safe(
        genre=genre,
        mood=preset.mood,
        instrumentation=preset.instrumentation,
        tempo=f"{preset.tempo} bpm" if preset.tempo else "",
        energy=_ENERGY.get(preset.energy, ""),
        complexity=_COMPLEX.get(preset.complexity, ""),
    )
    text = artist.prompt_template.format_map(values)
    extra = [v for v in (values["energy"], values["complexity"]) if v and v not in text]
    parts = [p.strip() for p in (text + ", " + ", ".join(extra)).split(",")]
    return ", ".join(p for p in parts if p)
