"""Whisper and breath fix.

Where the K3 actor is not voiced (whispers, breaths, consonants, closures), the converted line may not be louder than
the actor (level-matched per line) + MARGIN dB. RVC smears whispered words: it fills the short silence before k/t/p
and keeps hissing after the actor stops. Frames within 20 ms of the actor's voicing are never touched.
Gain only, down to -30 dB, 10 ms smoothing.
"""

import numpy as np
from scipy.ndimage import binary_dilation, uniform_filter1d

from . import pitch
from .audio import frames_to_samples, level_offset, rms_db
from .batch import guided_cli, run_guided


def apply(y: np.ndarray, sr: int, guide: np.ndarray, voiced: np.ndarray, margin_db: float = 0.0) -> np.ndarray:
    """voiced: the actor's voicing every 10 ms (pitch > 0)."""
    hop = int(sr * 0.005)
    ea, eo = rms_db(guide, hop), rms_db(y, hop)
    m = min(len(ea), len(eo))
    ea, eo = ea[:m], eo[:m]
    off = level_offset(eo, ea)
    v = np.repeat(voiced, 2)[:m]  # 10 ms -> 5 ms frames
    v = binary_dilation(np.pad(v, (0, m - len(v))), iterations=4)  # +-20 ms guard
    g = np.where(v, 0, np.clip(ea + off + margin_db - eo, -30, 0))
    g = uniform_filter1d(np.minimum(g, 0), 2)
    return y * 10 ** (frames_to_samples(g, hop, len(y), hop / 2) / 20)


def main(argv=None):
    p = guided_cli(__doc__, lambda p: p.add_argument("--margin", type=float, default=0.0, help="dB (approved: 0)"))
    a = p.parse_args(argv)
    run_guided(a, lambda y, sr, g: apply(y, sr, g, pitch.f0(g, sr) > 0, a.margin))
