"""DEMO provider: synthesises a simple pad so the whole pipeline can run without a GPU.

This is NOT a music generator and must never be used for release. It exists to exercise
processing, QC, review, release and export end to end.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf

from .base import GenerationRequest, GenerationResult, MusicGenerationProvider, ProviderStatus

SR = 44100
_SCALE = [0, 2, 4, 7, 9]  # major pentatonic


class DemoProvider(MusicGenerationProvider):
    name = "demo"
    label = "DEMO (suono sintetico, non per la pubblicazione)"
    is_demo = True
    verified = True  # verified to do what it claims: produce test audio
    max_duration_s = 40
    notes = "Genera un pad sintetico di prova. Serve solo a provare la pipeline."

    def check(self) -> ProviderStatus:
        return ProviderStatus(True, "sempre disponibile")

    def generate(self, request: GenerationRequest, dest_dir: Path) -> GenerationResult:
        rng = np.random.default_rng(request.seed)
        dur = min(request.duration_s, self.max_duration_s)
        t = np.arange(int(dur * SR)) / SR
        root = 110 * 2 ** (rng.integers(0, 12) / 12)
        out = np.zeros((2, t.size))
        for ch in range(2):
            for _ in range(4):
                semi = _SCALE[rng.integers(0, len(_SCALE))] + 12 * rng.integers(0, 2)
                f = root * 2 ** (semi / 12) * (1 + rng.normal(0, 0.002))
                lfo = 0.6 + 0.4 * np.sin(2 * np.pi * rng.uniform(0.03, 0.2) * t + rng.uniform(0, 6.28))
                out[ch] += lfo * np.sin(2 * np.pi * f * t + rng.uniform(0, 6.28))
        out *= 0.12 * (0.5 + request.energy / 5)
        dest_dir.mkdir(parents=True, exist_ok=True)
        path = dest_dir / "original.wav"
        sf.write(path, out.T.astype(np.float32), SR, subtype="PCM_16")
        return GenerationResult(path=path, seed=request.seed, cost=0.0, info={"demo": True})
