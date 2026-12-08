"""OG Rikiya's pitch for each paired line, with a voice check so other speakers in the Y3R window don't count.

Window = paired Y3R span +-0.3 s, in the separated Y3R vocals. Every 0.25 s a 1.5 s slice is compared with Rikiya's
voice (the reference set) and with every other speaker's voice (Y3R lines the K3 subtitles credit to them); a slice
is Rikiya's unless someone else is closer by more than 0.05. OG level = median pitch of Rikiya's voiced frames
(at least 20 needed). Checked on r00: 0.9 st mean error against hand-checked levels.
Output TSV: scene, index, Y3R scene, level Hz (0 = none), first and last voiced time.
"""

import argparse
import collections
from pathlib import Path

import numpy as np

from . import config, pitch
from .audio import load_mono
from .tsv import read_tsv

SR = 16000
WINDOW_PAD, SLICE, STEP, MARGIN = 0.3, 1.5, 0.25, 0.05


def load_16k(path) -> np.ndarray:
    y, sr = load_mono(path)
    return pitch.to_16k(y, sr)


class Voices:
    def __init__(self, ref_dir: Path, others_tsv: str, iso_dir: Path):
        from resemblyzer import VoiceEncoder

        self.enc = VoiceEncoder(verbose=False)
        self.iso_dir = iso_dir
        self.cache = {}
        refs = sorted(Path(ref_dir).glob("*.wav"))
        if not refs:
            raise SystemExit(f"no reference lines in {ref_dir}")
        self.rikiya = self.centroid(load_16k(f) for f in refs)
        spans = collections.defaultdict(list)
        for spk, s, a, b, *_ in read_tsv(others_tsv):
            spans[spk].append((s, float(a), float(b)))
        self.others = {
            k: self.centroid(self.scene(s)[int(a * SR) : int(b * SR)] for s, a, b in v)
            for k, v in spans.items()
            if len(v) >= 2
        }
        print("voice references:", {k: len(spans[k]) for k in self.others}, flush=True)

    def centroid(self, clips) -> np.ndarray:
        v = np.mean([self.enc.embed_utterance(c) for c in clips], 0)
        return v / np.linalg.norm(v)

    def scene(self, s: str) -> np.ndarray:
        if s not in self.cache:
            self.cache[s] = load_16k(self.iso_dir / f"{s}.wav")
        return self.cache[s]

    def is_rikiya(self, clip: np.ndarray) -> bool:
        e = self.enc.embed_utterance(clip)
        return e @ self.rikiya > max([e @ o for o in self.others.values()] + [0]) - MARGIN


def level(v: Voices, y: np.ndarray) -> tuple[float, int, int]:
    """(median Hz of Rikiya's voiced frames or 0, first and last such 10 ms frame or -1)."""
    f0 = pitch.rmvpe().infer_from_audio(y, thred=0.03)
    keep = np.zeros(len(f0), bool)
    for c in np.arange(0, max(len(y) / SR - SLICE, 0) + 0.01, STEP):
        w = y[int(c * SR) : int((c + SLICE) * SR)]
        if len(w) < SR // 2 or np.abs(w).max() < 1e-3:
            continue
        if v.is_rikiya(w):
            keep[int(c * 100) : int((c + SLICE) * 100)] = True
    vt = np.where(keep & (f0 > 0))[0]
    return (float(np.median(f0[vt])) if len(vt) >= 20 else 0.0), (vt[0] if len(vt) else -1), (vt[-1] if len(vt) else -1)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("pairs_tsv", help="output of 'match'")
    p.add_argument("others_tsv", help="other speakers' spans from 'match'")
    p.add_argument("iso_dir", type=Path, help="separated Y3R scene vocals (<scene>.wav)")
    p.add_argument("out_tsv")
    p.add_argument("--ref-dir", type=Path, default=config.RIKIYA_REF_DIR)
    a = p.parse_args(argv)
    v = Voices(a.ref_dir, a.others_tsv, a.iso_dir)
    with open(a.out_tsv, "w", encoding="utf8") as out:
        for q in read_tsv(a.pairs_tsv):
            sc, i, s = q[0], q[1], q[3]
            if s == "-":
                out.write(f"{sc}\t{i}\t-\t0\t0\t0\n")
                continue
            t0, t1 = max(0, float(q[4]) - WINDOW_PAD), float(q[5]) + WINDOW_PAD
            lvl, first, last = level(v, v.scene(s)[int(t0 * SR) : int(t1 * SR)])
            span = f"{t0 + first / 100:.2f}\t{t0 + last / 100:.2f}" if first >= 0 else "0.00\t0.00"
            out.write(f"{sc}\t{i}\t{s}\t{lvl:.0f}\t{span}\n")
            out.flush()
    print("done")
