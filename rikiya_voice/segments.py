"""Rikiya's cutscene segments from the game's own subtitles (speaker 148, 30 fps frames).

Subtitle time and audio time can differ (r00_0601 is offset 167 s; r11_0800 drifts by 4-8 s), so every subtitle is
first aligned to the speech around it: one offset per scene, then a per-line offset (best match of the lines within
+-15 s), median-smoothed. Aligned subtitles go to WORK/subs_aligned.tsv. Each Rikiya span is then widened to the
edges of the speech it sits in, never into another speaker's line.
"""

import argparse
import collections
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

from . import config
from .formats import decode
from .tsv import read_tsv

FPS = 30.0
GROW = 0.6  # s a span may widen at each end to reach the edge of its speech
PAD = 0.05  # s added at both ends
FRAMES_PER_S = 50  # 20 ms analysis frames


def read_subs(path: str | Path) -> dict[str, list[tuple[float, float, str, str]]]:
    by = collections.defaultdict(list)
    for sc, a, b, spk, txt, *_ in read_tsv(path):
        by[sc].append((float(a) / FPS, float(b) / FPS, spk, txt))
    return by


def speech_frames(center: np.ndarray, sr: int) -> np.ndarray:
    """True for 20 ms frames within 35 dB of the scene's loudest frame (and above -60 dB)."""
    hop = sr // FRAMES_PER_S
    e = 20 * np.log10(np.sqrt(np.add.reduceat(center**2, np.arange(0, len(center), hop)) / hop) + 1e-7)
    return e > max(e.max() - 35, -60)


def match_score(spans: np.ndarray, cs: np.ndarray, off: float, n_speech: int) -> float:
    """How much speech the subtitle spans cover when shifted by -off seconds (cs = cumulative speech count)."""
    i0 = np.clip(((spans[:, 0] - off) * FRAMES_PER_S).astype(int), 0, len(cs) - 1)
    i1 = np.clip(((spans[:, 1] - off) * FRAMES_PER_S).astype(int), 0, len(cs) - 1)
    return (cs[i1] - cs[i0]).sum() / np.sqrt(max((i1 - i0).sum(), 1) * max(n_speech, 1))


def align(lines, speech: np.ndarray) -> tuple[float, list[float]]:
    """Scene offset and smoothed per-line offsets (seconds to subtract from subtitle times)."""
    cs = np.r_[0, np.cumsum(speech)]
    sp = np.array([(a, b) for a, b, *_ in lines])
    g = max(np.arange(-5, 200, 0.1), key=lambda o: match_score(sp, cs, o, speech.sum()))
    loc = []
    for a, *_ in lines:
        w = sp[np.abs(sp[:, 0] - a) <= 15]
        lo = int(max(0, (w[:, 0].min() - g - 9) * FRAMES_PER_S))
        hi = int((w[:, 1].max() - g + 9) * FRAMES_PER_S)

        def score(o, w=w, lo=lo, hi=hi):
            return match_score(w, cs, o, speech[lo:hi].sum())

        best = max(np.arange(g - 9, g + 3, 0.1), key=score)
        loc.append(best if score(best) > score(g) + 0.15 else g)  # leave the scene offset only on clear evidence
    return float(g), [float(np.median(loc[max(0, i - 2) : i + 3])) for i in range(len(loc))]


def rikiya_spans(lines, speech: np.ndarray, duration: float) -> list[list[float]]:
    def t2f(t):
        return min(len(speech) - 1, max(0, int(t * FRAMES_PER_S)))

    others = [(a, b) for a, b, s, _ in lines if s != config.RIKIYA_SPEAKER_ID]

    def blocked(t):  # inside someone else's line
        return any(a + 0.1 < t < b - 0.1 for a, b in others)

    segs = []
    for a, b, s, _ in sorted(lines):
        if s != config.RIKIYA_SPEAKER_ID:
            continue
        lim = a - GROW
        while a - 0.02 > lim and speech[t2f(a - 0.02)] and not blocked(a - 0.02):
            a -= 0.02
        lim = b + GROW
        while b + 0.02 < lim and speech[t2f(b + 0.02)] and not blocked(b + 0.02):
            b += 0.02
        a, b = max(0, a - PAD), min(duration, b + PAD)
        if b - a < 0.2:
            continue
        if segs and a - segs[-1][1] < 0.3:
            segs[-1][1] = max(segs[-1][1], b)
        else:
            segs.append([a, b])
    return segs


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("subs_tsv", help="output of 'subs'")
    p.add_argument("out_tsv")
    p.add_argument("work", type=Path, help="work folder; decoded scenes are cached in WORK/full")
    a = p.parse_args(argv)
    (a.work / "full").mkdir(parents=True, exist_ok=True)
    total, n, scenes = 0.0, 0, set()
    with open(a.out_tsv, "w", encoding="utf8") as out, open(a.work / "subs_aligned.tsv", "w", encoding="utf8") as al:
        for sid, lines in sorted(read_subs(a.subs_tsv).items()):
            if not any(s == config.RIKIYA_SPEAKER_ID for _, _, s, _ in lines):
                continue
            awb = list(config.K3_STREAM.glob(f"auth_{sid}_*.awb"))
            if len(awb) != 1:
                sys.exit(f"scene {sid}: expected one auth_{sid}_*.awb, found {len(awb)}")
            sc = awb[0].stem[5:]
            full = a.work / "full" / f"{sc}.wav"
            if not full.exists():
                decode(awb[0], full)
            x, sr = sf.read(full)
            if x.ndim < 2 or x.shape[1] < 3:
                sys.exit(f"{sc}: expected 6-channel scene audio, got shape {x.shape}")
            speech = speech_frames(x[:, 2], sr)  # channel 2 = center (dialogue)
            g, loc = align(lines, speech)
            lines = [(s - o, e - o, spk, t) for (s, e, spk, t), o in zip(lines, loc, strict=True)]
            print(f"{sid} global offset {g:6.1f}  per-line offsets {min(loc):6.1f}..{max(loc):6.1f}", flush=True)
            for s, e, spk, t in lines:
                al.write(f"{sc}\t{s:.2f}\t{e:.2f}\t{spk}\t{t}\n")
            for s, e in rikiya_spans(lines, speech, len(x) / sr):
                out.write(f"{sc}\t{s:.2f}\t{e:.2f}\n")
                total += e - s
                n += 1
                scenes.add(sc)
    print("scenes", len(scenes), "segments", n, "seconds", round(total))
