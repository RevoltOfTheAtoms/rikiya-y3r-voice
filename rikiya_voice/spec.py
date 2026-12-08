"""Spectrogram sheet for comparing versions of one line.

Left: 0-16 kHz (hiss, tsss). Right: 0-1 kHz with the RMVPE pitch line (pitch level and movement); median pitch in
each title. Items: NAME=WAV or NAME=WAV@t0-t1 (seconds).
"""

import argparse

import librosa
import numpy as np

from . import pitch
from .audio import load_mono


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out_png")
    p.add_argument("title")
    p.add_argument("items", nargs="+", metavar="NAME=WAV[@t0-t1]")
    a = p.parse_args(argv)
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams["font.family"] = ["Yu Gothic", "MS Gothic", "sans-serif"]  # Japanese line names
    fig, ax = plt.subplots(
        len(a.items), 2, figsize=(16, 3.1 * len(a.items)), squeeze=False, gridspec_kw={"width_ratios": [3, 2]}
    )
    for r, item in enumerate(a.items):
        name, f = item.split("=", 1)
        t = None
        if "@" in f:
            f, t = f.split("@")
        y, sr = load_mono(f)
        if t:
            t0, t1 = map(float, t.split("-"))
            y = y[int(t0 * sr) : int(t1 * sr)]
        S = librosa.amplitude_to_db(np.abs(librosa.stft(y, n_fft=2048, hop_length=256)), ref=np.max)
        fr = librosa.fft_frequencies(sr=sr, n_fft=2048)
        ax[r, 0].pcolormesh(
            np.arange(S.shape[1]) * 256 / sr, fr / 1000, S, vmin=-80, vmax=0, cmap="magma", shading="auto"
        )
        ax[r, 0].set_ylim(0, min(16, sr / 2000))
        ax[r, 0].set_ylabel("kHz")
        f0 = pitch.f0(y, sr)
        md = np.median(f0[f0 > 0]) if (f0 > 0).any() else 0
        S2 = librosa.amplitude_to_db(np.abs(librosa.stft(y, n_fft=8192, hop_length=256)), ref=np.max)
        fr2 = librosa.fft_frequencies(sr=sr, n_fft=8192)
        ax[r, 1].pcolormesh(np.arange(S2.shape[1]) * 256 / sr, fr2, S2, vmin=-70, vmax=0, cmap="magma", shading="auto")
        ax[r, 1].set_ylim(0, 1000)
        ax[r, 1].plot(np.arange(len(f0)) / 100, np.where(f0 > 0, f0, np.nan), c="cyan", lw=1.5)
        ax[r, 1].set_ylabel("Hz")
        ax[r, 0].set_title(name, loc="left", fontsize=11)
        ax[r, 1].set_title(f"pitch median {md:.0f} Hz", loc="left", fontsize=11)
    fig.suptitle(a.title, fontsize=13)
    fig.tight_layout()
    fig.savefig(a.out_png, dpi=80)
    print("saved", a.out_png)
