"""Regression against the approved v4 build: each fix step, run on that build's own input, must reproduce its output.

Needs the local working folder (game-derived audio, not in the repo); skipped when it is absent, e.g. in CI.
Compares the 16-bit samples the old scripts wrote; they must be identical.
Run: RIKIYA_WORK=<work folder> pytest tests/test_regression_local.py
"""

import io
import os
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from rikiya_voice import crisp, dehiss, hfguide, onset, pitch, whisper
from rikiya_voice.audio import load_guide, load_mono
from rikiya_voice.batch import source_name

WORK = Path(os.environ.get("RIKIYA_WORK", "."))
N = int(os.environ.get("REGRESSION_LINES", "12"))
TALK, CUT, ROLL = WORK / "k3_speech", WORK / "dub/cut3/seg", WORK / "test/roll"

CASES = [  # step, actor dir, input dir, approved output dir
    ("dehiss", None, ROLL / "talk2/rvc", ROLL / "talk2/fix"),
    ("crisp", TALK, ROLL / "talk2/fix", ROLL / "talk2/crisp"),
    ("hfguide", TALK, ROLL / "talk2/crisp", ROLL / "talk2/hfg"),
    ("onset", TALK, ROLL / "talk2/hfg", ROLL / "v4/talk_on"),
    ("whisper", TALK, ROLL / "v4/talk_on", ROLL / "v4/talk"),
    ("onset", CUT, ROLL / "v4/cut_hfg", ROLL / "v4/cut_on"),
    ("whisper", CUT, ROLL / "v4/cut_on", ROLL / "v4/cut"),
]


def run(step, y, sr, guide):
    if step == "dehiss":
        return dehiss.apply(y, sr, shelf_db=0.0)
    if step == "crisp":
        return crisp.apply(y, sr, guide)
    if step == "hfguide":
        return hfguide.apply(y, sr, guide, margin_db=6.0)
    if step == "onset":
        return onset.apply(y, sr, guide, pitch.median_pitch(y, sr, min_frames=11))
    return whisper.apply(y, sr, guide, pitch.f0(guide, sr) > 0, margin_db=0.0)


@pytest.mark.parametrize(
    ("step", "src", "inp", "approved"), CASES, ids=[f"{c[0]}:{c[2].parent.name}/{c[2].name}" for c in CASES]
)
def test_matches_approved_build(step, src, inp, approved):
    if not approved.is_dir():
        pytest.skip("local working data not available")
    files = sorted(inp.glob("*.wav"))
    files = files[:: max(1, len(files) // N)][:N]  # spread across the set
    for f in files:
        y, sr = load_mono(f)
        guide = load_guide(src / source_name(f.name), sr, len(y)) if src else None
        buf = io.BytesIO()
        sf.write(buf, run(step, y, sr, guide), sr, format="WAV", subtype="PCM_16")  # same write path as the old scripts
        buf.seek(0)
        out = sf.read(buf, dtype="int16")[0].astype(int)
        ref = sf.read(approved / f.name, dtype="int16")[0].astype(int)
        assert out.shape == ref.shape, f.name
        diff = np.abs(out - ref).max()
        assert diff == 0, f"{f.name}: differs by up to {diff} LSB"
