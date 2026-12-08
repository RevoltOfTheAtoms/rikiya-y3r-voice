"""Decode cutscene audio and keep the center (dialogue) channel as mono 16-bit WAV.

6-channel files keep channel 2 (center); files with fewer channels are mixed to mono.
Examples: centers k3_centers "<K3>/runtime/media/data/stream/auth_*.awb"
          centers y3_centers "<Y3>/data/auth/*/*.adx"
"""

import argparse
import glob
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

from .formats import decode


def center(x: np.ndarray) -> np.ndarray:
    if x.ndim == 1:
        return x
    return x[:, 2] if x.shape[1] >= 6 else x.mean(1).astype(x.dtype)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("out_dir", type=Path)
    p.add_argument("pattern", help="glob of game audio files (quote it)")
    a = p.parse_args(argv)
    files = sorted(glob.glob(a.pattern))
    if not files:
        sys.exit(f"no files match {a.pattern}")
    a.out_dir.mkdir(parents=True, exist_ok=True)
    for f in files:
        o = a.out_dir / (Path(f).stem.removeprefix("auth_") + ".wav")
        if o.exists():
            continue
        tmp = o.with_suffix(".tmp.wav")
        decode(f, tmp)
        x, sr = sf.read(tmp, dtype="int16")
        tmp.unlink()
        sf.write(o, center(x), sr, subtype="PCM_16")
        print(o.stem, x.shape[1] if x.ndim > 1 else 1, sr, round(len(x) / sr, 1), flush=True)
