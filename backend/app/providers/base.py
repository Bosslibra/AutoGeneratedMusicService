"""MusicGenerationProvider: the single interface every generator implements."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path


class ProviderError(Exception):
    """Raised by providers. retryable=False fails the track immediately."""

    def __init__(self, message: str, retryable: bool = True):
        super().__init__(message)
        self.retryable = retryable


@dataclass
class GenerationRequest:
    prompt: str
    duration_s: int
    negative_prompt: str = ""
    seed: int = 0
    bpm: int | None = None
    genre: str = ""
    subgenre: str = ""
    mood: str = ""
    instrumentation: str = ""
    energy: int = 3
    complexity: int = 3
    extra: dict = field(default_factory=dict)


@dataclass
class GenerationResult:
    path: Path  # audio file written by the provider into dest_dir
    seed: int | None = None
    cost: float = 0.0  # currency units; 0 for local models
    info: dict = field(default_factory=dict)


@dataclass
class ProviderStatus:
    available: bool
    detail: str = ""


class MusicGenerationProvider(ABC):
    name: str = ""
    label: str = ""
    is_demo: bool = False  # demo providers must never be shown as production
    verified: bool = False  # True only once tested against the real service
    supports_negative_prompt: bool = False
    supports_bpm: bool = False
    max_duration_s: int = 240
    notes: str = ""

    @abstractmethod
    def check(self) -> ProviderStatus:
        """Cheap availability check (no generation)."""

    @abstractmethod
    def generate(self, request: GenerationRequest, dest_dir: Path) -> GenerationResult:
        """Blocking generation; runs in a worker thread. Write the audio into dest_dir."""

    def describe(self) -> dict:
        st = self.check()
        return {
            "name": self.name,
            "label": self.label,
            "demo": self.is_demo,
            "verified": self.verified,
            "available": st.available,
            "detail": st.detail,
            "supports_negative_prompt": self.supports_negative_prompt,
            "supports_bpm": self.supports_bpm,
            "max_duration_s": self.max_duration_s,
            "notes": self.notes,
        }
