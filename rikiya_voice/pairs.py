"""Pair every K3 Rikiya cutscene segment with the same line in Y3R, by subtitle text.

1. text of each K3 segment = K3 subtitle lines of Rikiya that overlap it
2. which Y3R scene each K3 scene is: vote with long lines (>= 6 chars, >= 60% same text)
3. match each segment inside its Y3R scene(s) against runs of 1-3 Y3R transcript lines
4. position rule: an unpaired line between two paired lines of the same Y3R scene is looked for where it should be
   (both games keep the scene's order), accepting a weaker match (>= 0.4) within 3 s of that spot
Also writes Y3R spans of OTHER speakers' long lines: voice references used to reject non-Rikiya audio.
Output TSV: scene, index, text, Y3R scene or -, start, end, score, rule.
"""

import argparse
import collections
import difflib
import re

import numpy as np

from . import config
from .tsv import read_tsv

NONE = (0, None, 0, 0)  # (score, y3r scene, start, end)


def norm(s: str) -> str:
    """Text without spaces, punctuation and long-vowel marks, so the two games' subtitles compare."""
    return re.sub(r"[\s　!！?？…、。,.・「」『』~〜ー―\-]", "", s)


def sim(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, a, b).ratio()


def overlaps(a: float, b: float, x) -> bool:
    return min(b, x[1]) - max(a, x[0]) > 0.2


def load(segments, subs_aligned, y3_transcript):
    segs = collections.defaultdict(list)
    for sc, a, b, *_ in read_tsv(segments):
        segs[sc].append((float(a), float(b)))
    subs = collections.defaultdict(list)
    for p in read_tsv(subs_aligned):
        subs[p[0]].append((float(p[1]), float(p[2]), p[3], p[4]))
    y3 = collections.defaultdict(list)
    for p in read_tsv(y3_transcript):
        if len(p) >= 4 and "None" not in p[1:3]:
            y3[p[0].replace("\\", "/").split("/")[-1][:-4]].append((float(p[1]), float(p[2]), norm(p[3])))
    return segs, subs, y3


class Matcher:
    def __init__(self, y3):
        # every run of 1, 2 or 3 consecutive transcript lines: (start, end, text)
        self.cands = {
            s: [
                (e[i][0], e[i + k - 1][1], "".join(x[2] for x in e[i : i + k]))
                for k in (1, 2, 3)
                for i in range(len(e) - k + 1)
            ]
            for s, e in y3.items()
        }

    def best(self, text: str, scenes, near: float | None = None):
        return max(
            (
                (sim(text, c[2]), s, c[0], c[1])
                for s in scenes
                for c in self.cands[s]
                if c[2] and (near is None or abs((c[0] + c[1]) / 2 - near) < 3)
            ),
            default=NONE,
        )


def pair_scene(ss, sub, mt: Matcher):
    rk = config.RIKIYA_SPEAKER_ID
    lines = [(x[0], x[1], norm(x[3])) for x in sub if x[2] == rk and norm(x[3])]
    votes = collections.Counter(m[1] for m in (mt.best(t, mt.cands) for _, _, t in lines if len(t) >= 6) if m[0] >= 0.6)
    ysc = [s for s, n in votes.most_common(2) if n >= 2 or (n >= 1 and len(votes) == 1)]
    lm = [(a, b, t, mt.best(t, ysc) if ysc else NONE) for a, b, t in lines]  # each subtitle line on its own
    res = []
    for a, b in ss:
        t = "".join(x[2] for x in lm if overlaps(a, b, x))
        ms = [x[3] for x in lm if overlaps(a, b, x) and x[3][0] >= 0.6 and (len(x[2]) >= 4 or x[3][0] >= 0.8)]
        ok = bool(ms) and len({m[1] for m in ms}) == 1 and max(m[3] for m in ms) - min(m[2] for m in ms) < 15
        m = (np.mean([m[0] for m in ms]), ms[0][1], min(m[2] for m in ms), max(m[3] for m in ms)) if ok else NONE
        whole = mt.best(t, ysc) if ysc and t else NONE  # whole segment text: tighter span when it matches
        if whole[0] >= 0.6 and (len(t) >= 4 or whole[0] >= 0.8):
            m, ok = whole, True
        res.append([t, ok, m, "text"])
    for i, r in enumerate(res):  # position rule
        if r[1] or not r[0]:
            continue
        prv = next((j for j in range(i - 1, -1, -1) if res[j][1] and res[j][3] == "text"), None)
        nxt = next((j for j in range(i + 1, len(res)) if res[j][1] and res[j][3] == "text"), None)
        if prv is None or nxt is None or res[prv][2][1] != res[nxt][2][1]:
            continue
        k0, k1 = sum(ss[prv]) / 2, sum(ss[nxt]) / 2
        y0, y1 = (res[prv][2][2] + res[prv][2][3]) / 2, (res[nxt][2][2] + res[nxt][2][3]) / 2
        if k1 <= k0 or y1 <= y0:
            continue
        at = y0 + (sum(ss[i]) / 2 - k0) * (y1 - y0) / (k1 - k0)
        c = mt.best(r[0], [res[prv][2][1]], near=at)
        if c[0] >= 0.4:
            r[1], r[2], r[3] = True, c, "position"
    return res, ysc


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("out_tsv")
    p.add_argument("others_tsv", help="output: other speakers' Y3R spans (speaker, scene, start, end, text)")
    p.add_argument("--segments", default="k3_segments_v3.tsv")
    p.add_argument("--subs", default="dub/cut3/subs_aligned.tsv", help="aligned subtitles from 'segments'")
    p.add_argument("--y3-transcript", default="y3_centers_tx.tsv", help="'transcribe' output for the Y3R scenes")
    a = p.parse_args(argv)
    segs, subs, y3 = load(a.segments, a.subs, a.y3_transcript)
    mt = Matcher(y3)
    tot = hit = 0
    used = set()
    with open(a.out_tsv, "w", encoding="utf8") as out, open(a.others_tsv, "w", encoding="utf8") as oth:
        for sc, ss in segs.items():
            res, ysc = pair_scene(ss, subs[sc], mt)
            for i, (t, ok, m, how) in enumerate(res):
                tot += 1
                hit += ok
                if ok:
                    used.add(m[1])
                cols = [sc, f"{i:03d}", t, m[1] if ok else "-", f"{m[2]:.2f}", f"{m[3]:.2f}", f"{m[0]:.2f}"]
                out.write("\t".join([*cols, how if ok else "-"]) + "\n")
            for x in subs[sc]:  # other speakers' long lines in the same Y3R scenes -> voice references
                t = norm(x[3])
                if x[2] != config.RIKIYA_SPEAKER_ID and len(t) >= 8 and ysc:
                    m = mt.best(t, ysc)
                    if m[0] >= 0.8:
                        oth.write(f"{x[2]}\t{m[1]}\t{m[2]:.2f}\t{m[3]:.2f}\t{t}\n")
    print(f"{hit}/{tot} K3 Rikiya cutscene segments paired with a Y3R line; Y3R scenes used: {sorted(used)}")
