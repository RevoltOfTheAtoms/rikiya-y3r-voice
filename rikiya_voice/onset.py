"""Sharpen smeared word starts.

At each word start in the K3 actor's line (same timing), the converted line's loudness in the +-20 ms around it is
made to follow the actor's rise, level-matched per line. Gain only: up to +10 dB where the conversion lags, down to
-12 dB where it starts early. Shout lines (median pitch > 220 Hz) get a +3 dB cap: big boosts made shouts rough.
If a boost would pass 0.98 the whole line is turned down; per-sample capping flattened peaks.
"""

import numpy as np
from scipy.ndimage import uniform_filter1d

from . import pitch
from .audio import frames_to_samples, level_offset, rms_db
from .batch import guided_cli, run_guided

SHOUT_HZ = 220


def onsets(e: np.ndarray) -> list[int]:
    """Frames (5 ms) where loudness jumps > 9 dB in 20 ms from a quiet start (> 25 dB below peak) to audible."""
    pk = e.max()
    return [i for i in range(4, len(e)) if e[i] - e[i - 4] > 9 and e[i - 4] < pk - 25 and e[i] > pk - 30]


def apply(
    y: np.ndarray,
    sr: int,
    guide: np.ndarray,
    median_f0: float | None,
    up_db: float = 10.0,
    up_shout_db: float = 3.0,
    smooth: int = 1,
) -> np.ndarray:
    up = up_shout_db if median_f0 is not None and median_f0 > SHOUT_HZ else up_db
    hop = int(sr * 0.005)
    ea, eo = rms_db(guide, hop), rms_db(y, hop)
    m = min(len(ea), len(eo))
    ea, eo = ea[:m], eo[:m]
    off = level_offset(eo, ea)
    w = np.zeros(m)
    for i in onsets(ea):
        w[max(0, i - 4) : i + 5] = 1
    w = uniform_filter1d(w, 3)  # taper the window edges
    g = uniform_filter1d(np.clip(ea + off - eo, -12, up) * w, smooth)
    # shortcut: frames are placed at i*hop + hop/2 although librosa centres them at i*hop (2.5 ms); kept because the
    # approved build used it - change only together with a listening check.
    out = y * 10 ** (frames_to_samples(g, hop, len(y), hop / 2) / 20)
    return out / max(1, np.abs(out).max() / 0.98)


def main(argv=None):
    def add(p):
        p.add_argument("--up", type=float, default=10.0, help="max boost, dB")
        p.add_argument("--up-shout", type=float, default=3.0, help="max boost on shout lines, dB")

    a = guided_cli(__doc__, add).parse_args(argv)
    run_guided(a, lambda y, sr, g: apply(y, sr, g, pitch.median_pitch(y, sr, min_frames=11), a.up, a.up_shout))
