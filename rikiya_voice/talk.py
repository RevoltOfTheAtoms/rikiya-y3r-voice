"""K3's Rikiya talk lines (speech_*_rikiya.awb banks). Needs cricodecs.

talk-export OUT_DIR       decode every line to <bank>_<n>.wav (n counts from 1)
talk-pack CONV_DIR OUT    rebuild the banks with the converted lines (<bank>_<n>_output.wav). Each line keeps the
                          original's sample count, sample rate and loudness, so timing and lip sync stay the same.
"""

import argparse
import io
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

from . import config
from .audio import fit_length, load_mono, resample, rms
from .formats import HCA_DELAY, decode, hca_config_like


def fit_line(y: np.ndarray, ysr: int, orig: np.ndarray, osr: int) -> np.ndarray:
    """Converted line at the original's rate, length and RMS, peak <= 0.98, pre-shifted for the encoder delay."""
    y = fit_length(resample(y, ysr, osr), len(orig))
    y = y * rms(orig) / rms(y)
    y /= max(1, np.abs(y).max() / 0.98)
    return np.r_[y[HCA_DELAY:], np.zeros(HCA_DELAY)]


def banks() -> list[Path]:
    found = sorted(config.K3_STREAM.glob("speech_*rikiya.awb"))
    if not found:
        sys.exit(f"no speech_*rikiya.awb in {config.K3_STREAM}")
    return found


def decode_line(cc, awb, i: int) -> tuple[np.ndarray, int]:
    y, sr = sf.read(io.BytesIO(cc.hca.decode(awb.file_bytes(i))))
    return (y.mean(1) if y.ndim > 1 else y), sr


def export_main(argv=None):
    p = argparse.ArgumentParser(description="Decode every Rikiya talk line to OUT_DIR/<bank>_<n>.wav.")
    p.add_argument("out_dir", type=Path)
    a = p.parse_args(argv)
    import cricodecs as cc

    a.out_dir.mkdir(parents=True, exist_ok=True)
    n = 0
    for src in banks():
        for i in range(cc.awb.load(str(src)).file_count):
            decode(src, a.out_dir / f"{src.stem}_{i + 1}.wav", subsong=i + 1)  # vgmstream: the decoder the sets used
            n += 1
    print("lines", n)


def pack_main(argv=None):
    p = argparse.ArgumentParser(description="Rebuild the talk banks with the converted lines.")
    p.add_argument("conv_dir", type=Path)
    p.add_argument("out_dir", type=Path)
    p.add_argument(
        "--allow-missing", action="store_true", help="keep the original audio for lines with no converted file"
    )
    a = p.parse_args(argv)
    import cricodecs as cc

    a.out_dir.mkdir(parents=True, exist_ok=True)
    srcs = banks()
    n_lines, missing = 0, []
    for src in srcs:
        awb = cc.awb.load(str(src))
        for i in range(awb.file_count):
            f = a.conv_dir / f"{src.stem}_{i + 1}_output.wav"
            if not f.exists():
                missing.append(f.name)
                continue
            orig, osr = decode_line(cc, awb, i)
            y, ysr = load_mono(f)
            b = io.BytesIO()
            sf.write(b, fit_line(y, ysr, orig, osr), osr, format="WAV", subtype="PCM_16")
            awb.replace_bytes(i, cc.hca.encode(b.getvalue(), hca_config_like(awb.file_bytes(i), osr, 1)))
            n_lines += 1
        if missing and not a.allow_missing:
            sys.exit(
                f"{len(missing)} talk lines have no converted file: {', '.join(missing[:5])} (use --allow-missing)"
            )
        awb.save(str(a.out_dir / src.name))
    if missing:
        print(f"warning: {len(missing)} lines kept the original audio: {', '.join(missing[:5])}", file=sys.stderr)
    print("banks", len(srcs), "lines", n_lines)
