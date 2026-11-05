"""Quality-control verdict from audio metrics + configurable thresholds."""
from __future__ import annotations

from .config import Settings


def evaluate(info: dict, metrics: dict, similarity: float | None, s: Settings) -> dict:
    """Return {passed, failures, warnings, ...}. Any failure => the track is auto-rejected."""
    fail: list[str] = []
    warn: list[str] = []

    dur = info.get("duration_s") or 0
    if dur < s.qc_min_duration_s:
        fail.append(f"durata {dur:.0f}s sotto il minimo ({s.qc_min_duration_s:.0f}s)")
    if dur > s.qc_max_duration_s:
        fail.append(f"durata {dur:.0f}s sopra il massimo ({s.qc_max_duration_s:.0f}s)")
    if metrics["clipping_ratio"] > s.qc_max_clipping_ratio:
        fail.append(f"clipping rilevato ({metrics['clipping_ratio']:.4%} dei campioni)")
    if metrics["silence_ratio"] > s.qc_max_silence_ratio:
        fail.append(f"troppo silenzio ({metrics['silence_ratio']:.0%})")
    if metrics["longest_internal_silence_s"] > s.qc_max_internal_silence_s:
        fail.append(f"buco di silenzio di {metrics['longest_internal_silence_s']:.1f}s")
    if metrics["lufs"] < s.qc_min_lufs:
        fail.append(f"volume troppo basso ({metrics['lufs']:.0f} LUFS)")
    if metrics["clicks"] > s.qc_max_clicks:
        fail.append(f"possibili click/artefatti ({metrics['clicks']})")
    if similarity is not None and similarity >= s.qc_similarity_reject:
        fail.append(f"quasi identica a un altro brano (similarita {similarity:.2f})")

    if similarity is not None and s.qc_similarity_warn <= similarity < s.qc_similarity_reject:
        warn.append(f"simile a un altro brano ({similarity:.2f})")
    if metrics["is_mono"]:
        warn.append("audio mono (canali identici)")
    if metrics["stereo_correlation"] < -0.3:
        warn.append("fase stereo problematica (compatibilita mono)")
    if abs(metrics["dc_offset"]) > 0.01:
        warn.append("offset DC")
    if info.get("sample_rate", 44100) < 44100:
        warn.append(f"sample rate basso ({info['sample_rate']} Hz)")
    if metrics["leading_silence_s"] > 3:
        warn.append(f"{metrics['leading_silence_s']:.0f}s di silenzio iniziale")

    return {"passed": not fail, "failures": fail, "warnings": warn}
