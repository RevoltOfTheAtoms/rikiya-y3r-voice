"""Invariants of the fix steps on synthetic audio: same length, gain only where documented, nothing boosted that
should only be cut."""

import librosa
import numpy as np
from conftest import SR, tone

from rikiya_voice import crisp, dehiss, hfguide, onset, whisper


def band_energy(y, lo, hi):
    S = np.abs(librosa.stft(y, n_fft=2048, hop_length=512)) ** 2
    fr = librosa.fft_frequencies(sr=SR, n_fft=2048)
    return S[(fr >= lo) & (fr < hi)].sum()


def test_dehiss_cuts_hiss_in_gaps_and_keeps_length(speech_like):
    y = speech_like(noise=0.01)
    out = dehiss.apply(y, SR)
    assert len(out) == len(y)
    gap = slice(int(0.55 * SR), int(0.65 * SR))
    assert band_energy(out[gap], 4000, 20000) < 0.2 * band_energy(y[gap], 4000, 20000)
    np.testing.assert_allclose(band_energy(out, 0, 3000), band_energy(y, 0, 3000), rtol=0.02)


def test_dehiss_shelf_zero_is_default():
    y = tone(9000, 0.5)
    np.testing.assert_allclose(dehiss.apply(y, SR), dehiss.apply(y, SR, shelf_db=0.0))


def test_crisp_only_turns_down(speech_like, rng):
    guide = speech_like()
    y = speech_like(noise=0.02)  # conversion "fills" the gaps
    out = crisp.apply(y, SR, guide)
    assert len(out) == len(y)
    assert np.all(np.abs(out) <= np.abs(y) + 1e-12)
    gap = slice(int(0.55 * SR), int(0.65 * SR))
    assert np.sqrt(np.mean(out[gap] ** 2)) < 0.5 * np.sqrt(np.mean(y[gap] ** 2))


def test_hfguide_leaves_low_band_and_never_boosts(speech_like, rng):
    guide = speech_like()
    y = speech_like() + 0.02 * rng.standard_normal(len(guide))  # added tsss
    out = hfguide.apply(y, SR, guide)
    assert len(out) == len(y)
    assert band_energy(out, 4500, 20000) < band_energy(y, 4500, 20000)
    np.testing.assert_allclose(band_energy(out, 0, 3500), band_energy(y, 0, 3500), rtol=0.01)


def test_onset_detects_word_starts():
    e = np.full(100, -80.0)
    e[40:60] = -10
    assert onsets_near(onset.onsets(e), 40)


def onsets_near(found, at):
    return any(abs(i - at) <= 4 for i in found)


def test_onset_boosts_late_start_with_headroom(speech_like):
    guide = speech_like()
    y = guide.copy()
    start = int(0.2 * SR)
    y[start : start + int(0.03 * SR)] *= 0.1  # conversion starts the word late
    out = onset.apply(y, SR, guide, median_f0=150.0)
    assert len(out) == len(y)
    seg = slice(start, start + int(0.02 * SR))
    assert np.abs(out[seg]).max() > 2 * np.abs(y[seg]).max()
    assert np.abs(out).max() <= 0.98 + 1e-9


def test_onset_caps_boost_on_shouts(speech_like):
    guide = speech_like()
    y = guide.copy()
    start = int(0.2 * SR)
    y[start : start + int(0.03 * SR)] *= 0.1
    seg = slice(start, start + int(0.02 * SR))
    normal = np.abs(onset.apply(y, SR, guide, median_f0=150.0)[seg]).max()
    shout = np.abs(onset.apply(y, SR, guide, median_f0=300.0)[seg]).max()
    assert shout < normal


def test_whisper_never_touches_voiced_frames_and_only_cuts(speech_like):
    guide = speech_like()
    y = speech_like(noise=0.02)
    voiced = np.zeros(int(len(y) / SR * 100), bool)  # 10 ms frames
    voiced[20:50] = voiced[70:100] = True
    out = whisper.apply(y, SR, guide, voiced)
    assert len(out) == len(y)
    assert np.all(np.abs(out) <= np.abs(y) + 1e-12)
    inside = slice(int(0.25 * SR), int(0.45 * SR))  # well inside the first voiced word
    np.testing.assert_allclose(out[inside], y[inside])
    gap = slice(int(0.55 * SR), int(0.65 * SR))
    assert np.sqrt(np.mean(out[gap] ** 2)) < 0.2 * np.sqrt(np.mean(y[gap] ** 2))
