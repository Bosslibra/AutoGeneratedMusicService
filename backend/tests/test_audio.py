import numpy as np

from app import audio, qc
from app.config import get_settings

SR = audio.SR


def _tone(seconds=30, amp=0.2, freq=220):
    t = np.arange(int(seconds * SR)) / SR
    x = (amp * np.sin(2 * np.pi * freq * t)).astype(np.float32)
    return np.stack([x, x * 0.9], axis=1)


def test_clean_tone_passes_qc():
    m = audio.analyze(_tone())
    v = qc.evaluate({"duration_s": 30, "sample_rate": SR}, m, None, get_settings())
    assert v["passed"], v


def test_clipping_is_detected():
    m = audio.analyze(np.clip(_tone(amp=3.0), -1, 1))
    assert m["clipping_ratio"] > 0.01
    v = qc.evaluate({"duration_s": 30, "sample_rate": SR}, m, None, get_settings())
    assert not v["passed"] and any("clipping" in f for f in v["failures"])


def test_silence_is_detected():
    data = _tone()
    data[SR * 5: SR * 25] = 0
    v = qc.evaluate({"duration_s": 30, "sample_rate": SR}, audio.analyze(data), None, get_settings())
    assert not v["passed"] and any("silenzio" in f for f in v["failures"])


def test_too_short_fails():
    v = qc.evaluate({"duration_s": 5, "sample_rate": SR}, audio.analyze(_tone(5)), None, get_settings())
    assert not v["passed"]


def test_master_respects_ceiling_gain_limit_and_input_untouched():
    data = _tone(amp=0.05)
    before = data.copy()
    out, _ = audio.master(data, audio.get_profile("ambient"))
    assert np.array_equal(data, before)
    assert np.abs(out).max() <= 10 ** (-1.0 / 20) + 1e-3
    mid = slice(SR * 10, SR * 11)
    gain = 20 * np.log10(np.abs(out[mid]).max() / np.abs(before[mid]).max())
    assert gain <= audio.MAX_GAIN_DB + 0.5
    assert abs(out[0, 0]) < 1e-3  # fade in starts from silence


def test_master_is_deterministic():
    data = _tone()
    a, _ = audio.master(data, audio.get_profile("lofi"))
    b, _ = audio.master(data, audio.get_profile("lofi"))
    assert np.array_equal(a, b)


def test_similarity_identical_vs_different():
    a = audio.embedding(_tone(freq=220))
    b = audio.embedding(_tone(freq=220))
    c = audio.embedding(_tone(freq=1300) * 0.3)
    assert audio.similarity(a, b) > 0.99
    assert audio.similarity(a, c) < audio.similarity(a, b)
