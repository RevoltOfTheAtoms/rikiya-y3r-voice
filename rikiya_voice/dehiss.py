"""Gentle de-hiss: up to -15 dB above 4 kHz in quiet frames (gaps and tails, where hiss is audible).

An optional always-on shelf above 8 kHz exists but the approved chain uses 0 dB: the shelf dulled the voice.
Keeps sample rate and length.
"""

import argparse
import sys
from pathlib import Path

import librosa
import numpy as np
from scipy.ndimage import uniform_filter1d

from .audio import load_mono, write_wav

N_FFT, HOP = 2048, 512


def apply(y: np.ndarray, sr: int, shelf_db: float = 0.0) -> np.ndarray:
    S = librosa.stft(y, n_fft=N_FFT, hop_length=HOP)
    fr = librosa.fft_frequencies(sr=sr, n_fft=N_FFT)
    lvl = 10 * np.log10((np.abs(S) ** 2).sum(0) + 1e-12)
    quiet = np.clip((np.percentile(lvl, 90) - 15 - lvl) / 15, 0, 1)  # 0 = speech, 1 = 30 dB below speech
    quiet = uniform_filter1d(quiet, 5)  # ~50 ms smoothing, no pumping
    g_db = np.zeros((len(fr), len(lvl)))
    g_db[fr > 8000] -= shelf_db
    g_db[fr > 4000] -= 15 * quiet[None, :]
    return librosa.istft(S * 10 ** (g_db / 20), hop_length=HOP, length=len(y))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("in_dir", type=Path)
    p.add_argument("out_dir", type=Path)
    p.add_argument("--shelf", type=float, default=0.0, help="always-on cut above 8 kHz, dB (approved: 0)")
    a = p.parse_args(argv)
    files = sorted(a.in_dir.glob("*.wav"))
    if not files:
        sys.exit(f"no .wav files in {a.in_dir}")
    a.out_dir.mkdir(parents=True, exist_ok=True)
    for f in files:
        y, sr = load_mono(f)
        write_wav(a.out_dir / f.name, apply(y, sr, a.shelf), sr)
    print("done", len(files))
