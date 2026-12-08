"""Folder runner for the per-line fix steps.

Converted lines are named <line>_output.wav (Applio's naming); the K3 actor's line with the same timing is <line>.wav
in the source folder. A converted line without its source is an error unless --allow-missing is given, so a gap in
the data can't silently ship the wrong audio.
"""

import argparse
import sys
from collections.abc import Callable
from pathlib import Path

import numpy as np

from .audio import load_guide, load_mono, write_wav


def source_name(conv_name: str) -> str:
    return conv_name.replace("_output.wav", ".wav")


def pairs(src_dir: Path, conv_dir: Path, allow_missing: bool) -> list[tuple[Path, Path]]:
    conv = sorted(Path(conv_dir).glob("*.wav"))
    if not conv:
        sys.exit(f"no .wav files in {conv_dir}")
    found = [(c, Path(src_dir) / source_name(c.name)) for c in conv]
    missing = [c.name for c, s in found if not s.exists()]
    if missing:
        msg = f"{len(missing)} converted lines have no source line in {src_dir}: {', '.join(missing[:5])}"
        if not allow_missing:
            sys.exit(msg + " (use --allow-missing to skip them)")
        print("warning:", msg, "- skipped", file=sys.stderr)
    return [(c, s) for c, s in found if s.exists()]


def guided_cli(description: str, add_args: Callable[[argparse.ArgumentParser], None] | None = None):
    """Argument parser for a step that reads SRC_DIR CONV_DIR OUT_DIR."""
    p = argparse.ArgumentParser(description=description)
    p.add_argument("src_dir", type=Path, help="K3 actor lines (<line>.wav)")
    p.add_argument("conv_dir", type=Path, help="converted lines (<line>_output.wav)")
    p.add_argument("out_dir", type=Path)
    p.add_argument("--allow-missing", action="store_true", help="skip converted lines that have no source line")
    if add_args:
        add_args(p)
    return p


def run_guided(args, process: Callable[[np.ndarray, int, np.ndarray], np.ndarray]) -> int:
    """process(converted, sr, actor_guide) -> fixed; output keeps the converted line's length and sample rate."""
    args.out_dir.mkdir(parents=True, exist_ok=True)
    jobs = pairs(args.src_dir, args.conv_dir, args.allow_missing)
    for conv, src in jobs:
        y, sr = load_mono(conv)
        out = process(y, sr, load_guide(src, sr, len(y)))
        if len(out) != len(y):
            raise RuntimeError(f"{conv.name}: length changed {len(y)} -> {len(out)}")
        write_wav(args.out_dir / conv.name, out, sr)
    print("done", len(jobs))
    return len(jobs)
