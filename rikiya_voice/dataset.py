"""Rebuild a training or reference set (dataset_v2, dataset_v3) from its manifest in docs/dataset/.

Each manifest row names one clip: a sample range of a vocal-separated Y3R scene (y3_iso), or one subsong of a Y3R
sound bank. Every rebuilt clip is checked against the SHA-256 the approved set had.
"""

import argparse
import hashlib
import sys
from pathlib import Path

import soundfile as sf

from .formats import decode
from .tsv import read_tsv

COLUMNS = ["file", "kind", "source", "subsong", "start", "end", "rate", "sha256"]


def scene_file(iso_dir: Path, scene: str) -> Path:
    """audio-separator names its output <scene>_(Vocals)_<model>.wav."""
    (m,) = sorted(iso_dir.glob(f"{scene}_(Vocals)*.wav")) or [iso_dir / f"{scene}.wav"]
    return m


def build(manifest: Path, iso_dir: Path, bank_dir: Path, out: Path) -> list[str]:
    """Write every clip of the manifest to out; return the files whose SHA-256 differs from the manifest."""
    rows = read_tsv(manifest)
    if rows[0] != COLUMNS:
        raise SystemExit(f"{manifest}: expected columns {COLUMNS}")
    out.mkdir(parents=True, exist_ok=True)
    scenes, differ = {}, []
    for file, kind, source, subsong, start, end, rate, sha in rows[1:]:
        dst = out / file
        if kind == "scene":
            if source not in scenes:
                y, sr = sf.read(scene_file(iso_dir, source))
                scenes[source] = (y.mean(1) if y.ndim > 1 else y, sr)
            y, sr = scenes[source]
            if sr != int(rate):
                raise SystemExit(f"{file}: {source} is {sr} Hz, the manifest says {rate}")
            sf.write(dst, y[int(start) : int(end)], sr)  # PCM_16, like the approved set
        elif kind == "bank":
            decode(bank_dir / source, dst, subsong=int(subsong))
        else:
            raise SystemExit(f"{file}: unknown kind {kind!r}")
        if hashlib.sha256(dst.read_bytes()).hexdigest() != sha:
            differ.append(file)
    return differ


def main(argv=None) -> None:
    p = argparse.ArgumentParser(prog="rv dataset", description=__doc__)
    p.add_argument("manifest", type=Path, help="docs/dataset/dataset_v2.tsv or dataset_v3.tsv")
    p.add_argument("out", type=Path, help="folder to write the clips to")
    p.add_argument("--iso", type=Path, default=Path("y3_iso"), help="vocal-separated Y3R scenes")
    p.add_argument("--banks", type=Path, default=Path("y3r_source/snda2"), help="Y3R sound banks (.acb)")
    a = p.parse_args(argv)
    differ = build(a.manifest, a.iso, a.banks, a.out)
    total = len(read_tsv(a.manifest)) - 1
    print(f"{total} clips, {total - len(differ)} identical to the approved set")
    if differ:
        print("differ:", " ".join(differ))
        sys.exit(1)
