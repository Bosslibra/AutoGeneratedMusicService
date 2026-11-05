"""Provider registry. Add a provider = add a class and register it here."""
from __future__ import annotations

from ..config import get_settings
from .acestep import AceStepProvider
from .base import MusicGenerationProvider, ProviderError
from .demo import DemoProvider

_REGISTRY: dict[str, type[MusicGenerationProvider]] = {
    AceStepProvider.name: AceStepProvider,
    DemoProvider.name: DemoProvider,
}


def register(cls: type[MusicGenerationProvider]) -> None:
    _REGISTRY[cls.name] = cls


def get_provider(name: str = "") -> MusicGenerationProvider:
    name = name or get_settings().default_provider
    if name not in _REGISTRY:
        raise ProviderError(f"provider sconosciuto: {name}", retryable=False)
    if name == "demo" and not get_settings().demo_provider_enabled:
        raise ProviderError("provider demo disabilitato", retryable=False)
    return _REGISTRY[name]()


def list_providers() -> list[dict]:
    out = []
    for name in _REGISTRY:
        if name == "demo" and not get_settings().demo_provider_enabled:
            continue
        out.append(get_provider(name).describe())
    return out
