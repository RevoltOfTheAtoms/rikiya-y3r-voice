"""Restore crisp consonant gaps.

Where the K3 actor's line goes near-silent inside speech (closures before k/t/p, pauses), the converted line is turned
down to the actor's level there. Timing is identical, so the actor's envelope is a valid guide. Only ever turns down.
"""

import numpy as np
from scipy.ndimage import uniform_filter1d

from .audio import frames_to_samples, level_offset, rms_db
from .batch import guided_cli, run_guided

HOP, FRAME = 64, 256


def apply(y: np.ndarray, sr: int, guide: np.ndarray) -> np.ndarray:
    ea, eo = rms_db(guide, HOP, FRAME), rms_db(y, HOP, FRAME)
    want = ea + level_offset(eo, ea)  # where the converted line should be, frame by frame
    w = np.clip((ea.max() - 30 - ea) / 10, 0, 1)  # act only where the actor is >30 dB below his peak
    g_db = np.minimum(0, want - eo) * w
    g_db = uniform_filter1d(g_db, 3)  # 3-frame smoothing (~4 ms), no clicks
    return y * frames_to_samples(10 ** (g_db / 20), HOP, len(y))


def main(argv=None):
    run_guided(guided_cli(__doc__).parse_args(argv), apply)
