"""Sanity guard for OG pitch targets. A line keeps the plain shift (no OG target) when:

- its target is more than 12 st from the same line converted at the plain +4 shift (wrong window: other voice, noise)
- its pair is out of scene order: outside the longest in-order run of Y3R start times (a repeated short line such as
  兄貴 matched to a later copy)
- its Y3R window is longer than 2x the K3 line + 2 s (mixed audio)
Output: the MAP for 'convert-target' (K3 segment path <TAB> OG Hz).
"""

import argparse
import collections
from pathlib import Path

import soundfile as sf

from . import pitch
from .audio import load_mono
from .tsv import read_tsv

MAX_ST = 12


def longest_ordered(starts: list[tuple[str, float]]) -> set[str]:
    """Ids of the longest run (in list order) whose start times never decrease."""
    best = [[x] for x in starts]
    for j in range(len(starts)):
        for k in range(j):
            if starts[k][1] <= starts[j][1] and len(best[k]) + 1 > len(best[j]):
                best[j] = best[k] + [starts[j]]
    return {x[0] for x in max(best, key=len)} if best else set()


def suspicious_pairs(pairs_tsv, seg_dir: Path) -> set[tuple[str, str]]:
    by_scene, bad = collections.defaultdict(list), set()
    for q in read_tsv(pairs_tsv):
        if q[3] == "-":
            continue
        by_scene[q[0]].append((q[1], float(q[4])))
        if float(q[5]) - float(q[4]) > 2 * sf.info(seg_dir / f"{q[0]}__{q[1]}.wav").duration + 2:
            bad.add((q[0], q[1]))
    for sc, v in by_scene.items():
        keep = longest_ordered(v)
        bad |= {(sc, i) for i, _ in v if i not in keep}
    return bad


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("og_levels_tsv")
    p.add_argument("plus4_dir", type=Path, help="the same lines converted at the plain +4 shift")
    p.add_argument("seg_dir", type=Path, help="K3 segments (<scene>__NNN.wav)")
    p.add_argument("map_out")
    p.add_argument("pairs_tsv")
    a = p.parse_args(argv)
    bad = suspicious_pairs(a.pairs_tsv, a.seg_dir)
    kept = dropped = 0
    with open(a.map_out, "w", encoding="utf8") as out:
        for sc, i, _, og, *_ in read_tsv(a.og_levels_tsv):
            og = float(og)
            if og <= 0:
                continue
            if (sc, i) in bad:
                print(sc, i, "DROPPED (order/window)")
                dropped += 1
                continue
            y, sr = load_mono(a.plus4_dir / f"{sc}__{i}_output.wav")
            p4 = pitch.median_pitch(y, sr)
            d = pitch.semitones(og, p4) if p4 else 0.0
            drop = abs(d) > MAX_ST
            print(f"{sc} {i}  OG {og:.0f}  +4 {p4 or 0:.0f}  diff {d:+.1f} st" + ("  DROPPED" if drop else ""))
            if drop:
                dropped += 1
                continue
            out.write(f"{a.seg_dir / f'{sc}__{i}.wav'}\t{og:.0f}\n")
            kept += 1
    print("kept", kept, "dropped", dropped)
