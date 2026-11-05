"""Audio analysis, mastering and similarity. CPU only (ffmpeg/ffprobe, numpy, pyloudnorm, librosa).

Mastering is deliberately gentle: a gain change toward the profile's LUFS target (limited so the
true-peak ceiling is respected and the gain never exceeds +/-MAX_GAIN_DB), plus fades. No limiter,
compressor or EQ by default, so dynamics are preserved. The original file is never modified.
"""
from __future__ import annotations

import json
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import pyloudnorm as pyln
import soundfile as sf

SR = 44100
MAX_GAIN_DB = 9.0
FRAME_S = 0.1


@dataclass(frozen=True)
class Profile:
    name: str
    target_lufs: float
    peak_ceiling_db: float
    fade_in_s: float
    fade_out_s: float
    highpass_hz: float | None = None  # optional EQ, off unless set


PROFILES: dict[str, Profile] = {
    "default": Profile("default", -16.0, -1.0, 1.5, 4.0),
    "lofi": Profile("lofi", -14.0, -1.0, 1.0, 3.0),
    "ambient": Profile("ambient", -18.0, -1.0, 4.0, 8.0, highpass_hz=20),
    "sleep": Profile("sleep", -20.0, -1.0, 6.0, 10.0, highpass_hz=20),
}


def get_profile(name: str) -> Profile:
    return PROFILES.get(name, PROFILES["default"])


# --------------------------------------------------------------------------------------------
def _run(cmd: list[str]) -> bytes:
    res = subprocess.run(cmd, capture_output=True, check=False)
    if res.returncode != 0:
        raise ValueError(f"{cmd[0]} failed: {res.stderr.decode(errors='replace')[-300:]}")
    return res.stdout


def probe(path: Path) -> dict:
    """File format validation + technical info via ffprobe. Raises ValueError for invalid audio."""
    out = _run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)])
    data = json.loads(out)
    streams = [s for s in data.get("streams", []) if s.get("codec_type") == "audio"]
    if not streams:
        raise ValueError("nessuno stream audio nel file")
    s = streams[0]
    return {
        "codec": s.get("codec_name"),
        "container": data.get("format", {}).get("format_name"),
        "sample_rate": int(s.get("sample_rate", 0)),
        "channels": int(s.get("channels", 0)),
        "bit_depth": int(s.get("bits_per_sample") or s.get("bits_per_raw_sample") or 0) or None,
        "duration_s": float(data.get("format", {}).get("duration") or s.get("duration") or 0),
        "bit_rate": int(data.get("format", {}).get("bit_rate") or 0) or None,
    }


def decode(path: Path) -> np.ndarray:
    """Decode to float32 stereo @ 44.1 kHz, shape (n, 2)."""
    raw = _run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"])
    arr = np.frombuffer(raw, dtype=np.float32)
    if arr.size < SR:
        raise ValueError("audio troppo corto o illeggibile")
    return arr.reshape(-1, 2).copy()


def _db(x: float) -> float:
    return float(20 * np.log10(max(x, 1e-9)))


def _silence_stats(mono: np.ndarray) -> dict:
    n = int(FRAME_S * SR)
    frames = mono[: mono.size // n * n].reshape(-1, n)
    rms_db = 20 * np.log10(np.sqrt((frames**2).mean(axis=1)) + 1e-9)
    silent = rms_db < -60.0
    lead = int(np.argmin(silent)) if not silent.all() else silent.size
    trail = int(np.argmin(silent[::-1])) if not silent.all() else silent.size
    longest = run = 0
    for v in silent[lead: silent.size - trail] if not silent.all() else []:
        run = run + 1 if v else 0
        longest = max(longest, run)
    return {
        "silence_ratio": float(silent.mean()),
        "leading_silence_s": lead * FRAME_S,
        "trailing_silence_s": trail * FRAME_S,
        "longest_internal_silence_s": longest * FRAME_S,
    }


def analyze(audio: np.ndarray) -> dict:
    """Loudness, peak, clipping, silence, stereo and artifact metrics for float audio (n, 2)."""
    mono = audio.mean(axis=1)
    peak = float(np.abs(audio).max())
    lufs = float(pyln.Meter(SR).integrated_loudness(audio))
    full_scale = np.abs(audio) >= 0.999
    # count only runs of >=3 consecutive full-scale samples as clipping
    flat = full_scale.any(axis=1).astype(np.int8)
    runs = np.convolve(flat, np.ones(3, dtype=np.int8), mode="valid") == 3
    clip_ratio = float(runs.sum() / max(flat.size, 1))

    left, right = audio[:, 0], audio[:, 1]
    corr = float(np.corrcoef(left, right)[0, 1]) if left.std() > 1e-9 and right.std() > 1e-9 else 1.0
    side_ratio = float(np.sqrt(((left - right) ** 2).mean()) / (np.sqrt((mono**2).mean()) + 1e-9))

    # clicks: sudden sample-to-sample jumps far above the typical level
    diff = np.abs(np.diff(mono))
    thresh = max(0.3, 40 * float(np.median(diff)) + 1e-6)
    clicks = int(((diff > thresh)[1:] & ~(diff > thresh)[:-1]).sum())

    return {
        "lufs": round(lufs, 2) if np.isfinite(lufs) else -120.0,
        "peak_dbfs": round(_db(peak), 2),
        "rms_dbfs": round(_db(float(np.sqrt((mono**2).mean()))), 2),
        "clipping_ratio": round(clip_ratio, 6),
        "dc_offset": round(float(mono.mean()), 5),
        "stereo_correlation": round(corr, 3),
        "stereo_width": round(side_ratio, 3),
        "is_mono": bool(side_ratio < 0.01),
        "clicks": clicks,
        **{k: round(v, 3) for k, v in _silence_stats(mono).items()},
    }


# --------------------------------------------------------------------------------------------
def master(audio: np.ndarray, profile: Profile) -> tuple[np.ndarray, list[str]]:
    """Gentle mastering. Returns (audio, log lines). Fully deterministic for a given profile."""
    log: list[str] = []
    out = audio.astype(np.float64).copy()

    if profile.highpass_hz:
        from scipy.signal import butter, sosfiltfilt

        sos = butter(2, profile.highpass_hz, btype="highpass", fs=SR, output="sos")
        out = sosfiltfilt(sos, out, axis=0)
        log.append(f"highpass {profile.highpass_hz:g} Hz")

    lufs = pyln.Meter(SR).integrated_loudness(out)
    if np.isfinite(lufs):
        wanted = profile.target_lufs - lufs
        peak_db = _db(float(np.abs(out).max()))
        room = profile.peak_ceiling_db - peak_db  # gain that keeps the peak under the ceiling
        gain = float(np.clip(min(wanted, room), -MAX_GAIN_DB, MAX_GAIN_DB))
        out *= 10 ** (gain / 20)
        log.append(
            f"gain {gain:+.2f} dB (da {lufs:.1f} LUFS verso {profile.target_lufs:.1f}; "
            f"limite picco {profile.peak_ceiling_db:.1f} dBFS)"
        )
    else:
        log.append("loudness non misurabile, nessun gain applicato")

    n = out.shape[0]
    fi, fo = min(int(profile.fade_in_s * SR), n // 4), min(int(profile.fade_out_s * SR), n // 2)
    if fi:
        out[:fi] *= np.linspace(0, 1, fi)[:, None]
    if fo:
        out[-fo:] *= np.linspace(1, 0, fo)[:, None]
    log.append(f"fade in {fi / SR:.1f}s, fade out {fo / SR:.1f}s")
    return np.clip(out, -1.0, 1.0).astype(np.float32), log


def write_master(path: Path, audio: np.ndarray) -> None:
    sf.write(path, audio, SR, format="FLAC", subtype="PCM_16")


# --------------------------------------------------------------------------------------------
# Similarity: a lightweight timbre/harmony fingerprint. HEURISTIC: thresholds need calibration on
# real generated music (see docs). Exact copies score ~1.0.
_SCALE = np.concatenate([np.full(12, 0.06), np.full(12, 25.0), np.full(12, 12.0), np.full(7, 6.0)])


def embedding(audio: np.ndarray) -> list[float]:
    import librosa  # lazy: heavy import

    mono = audio.mean(axis=1)[: SR * 120]
    y = librosa.resample(mono, orig_sr=SR, target_sr=22050)
    chroma = librosa.feature.chroma_stft(y=y, sr=22050)
    mfcc = librosa.feature.mfcc(y=y, sr=22050, n_mfcc=12)
    contrast = librosa.feature.spectral_contrast(y=y, sr=22050)
    vec = np.concatenate([chroma.mean(axis=1), mfcc.mean(axis=1), mfcc.std(axis=1), contrast.mean(axis=1)])
    return [round(float(v), 4) for v in vec]


def similarity(a: list[float], b: list[float]) -> float:
    d = np.linalg.norm((np.asarray(a) - np.asarray(b)) / _SCALE) / np.sqrt(len(_SCALE))
    return float(np.exp(-d))


def profile_dict(p: Profile) -> dict:
    return asdict(p)
