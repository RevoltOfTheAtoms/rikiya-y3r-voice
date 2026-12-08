"""Remove the "tsss" the conversion adds.

Above 4 kHz the converted line may be at most MARGIN dB brighter than the K3 actor at the same moment (relative to
each line's own 0-2 kHz voice level). Where it is brighter (noise on vowels, smeared s/ts) it is turned down, at most
15 dB, never up. Below 4 kHz, where the voice identity lives, nothing changes.
"""

from itertools import pairwise

import librosa
import numpy as np
from scipy.ndimage import uniform_filter1d

from .batch import guided_cli, run_guided

N_FFT, HOP = 2048, 512
EDGES = [4000, 5000, 6300, 8000, 10000, 12500, 16000, 24000]  # analysis bands, Hz


def _voice_level(P: np.ndarray, fr: np.ndarray) -> float:
    total = 10 * np.log10(P.sum(0) + 1e-12)
    low = 10 * np.log10(P[fr < 2000].sum(0) + 1e-12)
    return float(np.median(low[total > total.max() - 35]))


def apply(y: np.ndarray, sr: int, guide: np.ndarray, margin_db: float = 6.0) -> np.ndarray:
    Sy = librosa.stft(y, n_fft=N_FFT, hop_length=HOP)
    Sa = librosa.stft(guide, n_fft=N_FFT, hop_length=HOP)
    fr = librosa.fft_frequencies(sr=sr, n_fft=N_FFT)
    Py, Pa = np.abs(Sy) ** 2, np.abs(Sa) ** 2
    ry, ra = _voice_level(Py, fr), _voice_level(Pa, fr)
    centres, gains = [], []
    for b0, b1 in pairwise(EDGES):
        m = (fr >= b0) & (fr < b1)
        if not m.any():
            continue
        ey = 10 * np.log10(Py[m].sum(0) + 1e-12) - ry
        ea = 10 * np.log10(Pa[m].sum(0) + 1e-12) - ra
        centres.append(np.log(np.sqrt(b0 * min(b1, sr / 2))))
        gains.append(np.clip(ea + margin_db - ey, -15, 0))
    gb = uniform_filter1d(np.array(gains), 3, axis=1)  # ~40 ms smoothing, no pumping
    logf = np.log(np.maximum(fr, 1))
    g = np.zeros_like(Py)
    for t in range(gb.shape[1]):
        g[:, t] = np.interp(logf, centres, gb[:, t], left=0, right=gb[-1, t])
    g[fr < 4000] = 0
    return librosa.istft(Sy * 10 ** (g / 20), hop_length=HOP, length=len(y))


def main(argv=None):
    p = guided_cli(__doc__, lambda p: p.add_argument("--margin", type=float, default=6.0, help="dB (approved: 6)"))
    a = p.parse_args(argv)
    run_guided(a, lambda y, sr, g: apply(y, sr, g, a.margin))
