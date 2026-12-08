"""RVC conversion through Applio, with the two pitch rules.

convert-target: each cutscene line lands at OG Rikiya's pitch for the SAME line in Y3R (exact Hz; contour and
  timing kept). Pass 1 converts with RIKIYA_F0_TARGET = OG level (patches/applio-rikiya-f0.patch); pass 2
  re-converts a line whose output missed by more than 0.3 st, with the target corrected by the miss.
talk-groups: lines with no Y3R match get the talk rule, fitted on the 79 matched cutscene lines:
  OG = 0.79 x actor + 4.1 st (both in semitones above 100 Hz), capped at 300 Hz. Real Rikiya rises less than the K3
  actor when he raises his voice, so loud lines get a smaller shift. Lines are copied into p<shift> folders.
convert-groups: converts every p<shift> folder with Applio's batch_infer at that shift.
"""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

from . import config, pitch
from .audio import load_mono
from .tsv import read_tsv

# talk rule (fit on the 79 cutscene lines that have an OG target)
RULE_SLOPE, RULE_OFFSET_ST, RULE_CAP_HZ = 0.79, 4.1, 300.0
RULE_UNVOICED_ST = 1.8  # unvoiced/short lines are treated as a typical 111 Hz line
SHIFT_RANGE = (-2, 5)
RETRY_ST = 0.3


def talk_shift(actor_hz: float | None) -> int:
    """Whole-semitone shift the talk rule gives a line whose median pitch is actor_hz (None = unvoiced)."""
    x = 12 * np.log2(actor_hz / 100) if actor_hz else RULE_UNVOICED_ST
    target = min(RULE_SLOPE * x + RULE_OFFSET_ST, 12 * np.log2(RULE_CAP_HZ / 100))
    return int(np.clip(round(target - x), *SHIFT_RANGE))


def _rvc_args(a) -> list[str]:
    return [
        "--pth-path", str(Path(config.RVC_MODEL).resolve()),
        "--index-path", str(Path(config.RVC_INDEX_FILE).resolve()),
        "--index-rate", str(a.index_rate),
        "--protect", str(a.protect),
        "--f0-method", a.f0_method,
        "--export-format", "WAV",
    ]  # fmt: skip


def _applio(args: list[str], env: dict[str, str]) -> None:
    r = subprocess.run(
        [str(Path(config.APPLIO_PYTHON).resolve()), "core.py", *args],
        cwd=config.APPLIO,
        env={**os.environ, **env},
        capture_output=True,
        text=True,
    )
    if r.returncode != 0:
        raise RuntimeError(f"Applio failed ({' '.join(args[:1])}): {r.stderr[-2000:]}")


def _add_rvc_options(p: argparse.ArgumentParser) -> None:
    s = config.RVC_SETTINGS
    p.add_argument("--index-rate", type=float, default=s["index_rate"])
    p.add_argument("--protect", type=float, default=s["protect"])
    p.add_argument("--f0-method", default=s["f0_method"])


def convert_target_main(argv=None):
    p = argparse.ArgumentParser(
        description="Convert each line to an exact OG pitch. MAP.tsv: K3 wav <TAB> OG Hz or OG wav."
    )
    p.add_argument("map_tsv")
    p.add_argument("out_dir", type=Path)
    _add_rvc_options(p)
    a = p.parse_args(argv)
    a.out_dir.mkdir(parents=True, exist_ok=True)

    def level(path) -> float | None:
        y, sr = load_mono(path)
        return pitch.median_pitch(y, sr)

    def convert(k3: Path, out: Path, target: float) -> None:
        _applio(
            [
                "infer",
                "--input-path",
                str(k3.resolve()),
                "--output-path",
                str(out.resolve()),
                "--pitch",
                "0",
                *_rvc_args(a),
            ],
            {"RIKIYA_F0_SCALE": "1", "RIKIYA_F0_TARGET": f"{target:.2f}"},
        )

    failed = 0
    with open(a.out_dir.with_name(a.out_dir.name + "_targets.tsv"), "w", encoding="utf8") as log:
        for k3, og in read_tsv(a.map_tsv):
            k3 = Path(k3)
            o = float(og) if og.replace(".", "", 1).isdigit() else level(og)
            out = a.out_dir / f"{k3.stem}_output.wav"  # Applio's batch naming, so the fix steps pair it
            if o is None:
                print("no OG pitch, skipped", k3)
                continue
            t = o
            convert(k3, out, t)
            got = level(out)
            if got is not None and abs(pitch.semitones(got, o)) > RETRY_ST:
                t = o * o / got
                convert(k3, out, t)
                got = level(out)
            if got is None:
                print(f"{k3.name}: no voiced frames in the output, check it by ear", file=sys.stderr)
                failed += 1
                continue
            log.write(f"{k3.name}\t{o:.0f}\t{t:.0f}\t{got:.0f}\n")
            print(f"{k3.name}  OG {o:.0f} Hz -> AI {got:.0f} Hz ({pitch.semitones(got, o):+.1f} st)", flush=True)
    if failed:
        sys.exit(f"{failed} lines need a manual check")


def talk_groups_main(argv=None):
    p = argparse.ArgumentParser(description="Sort lines into p<shift> folders by the talk pitch rule.")
    p.add_argument("src_dir", type=Path)
    p.add_argument("group_dir", type=Path)
    a = p.parse_args(argv)
    plan: dict[int, int] = {}
    for f in sorted(a.src_dir.glob("*.wav")):
        y, sr = load_mono(f)
        s = talk_shift(pitch.median_pitch(y, sr, min_frames=11))
        plan[s] = plan.get(s, 0) + 1
        (a.group_dir / f"p{s}").mkdir(parents=True, exist_ok=True)
        shutil.copy(f, a.group_dir / f"p{s}" / f.name)
    print(dict(sorted(plan.items())))


def convert_groups_main(argv=None):
    p = argparse.ArgumentParser(description="Convert each p<shift> folder at its shift; all outputs go to OUT_DIR.")
    p.add_argument("group_dir", type=Path)
    p.add_argument("out_dir", type=Path)
    _add_rvc_options(p)
    a = p.parse_args(argv)
    a.out_dir.mkdir(parents=True, exist_ok=True)
    groups = sorted(a.group_dir.glob("p*"))
    if not groups:
        sys.exit(f"no p<shift> folders in {a.group_dir}")
    for g in groups:
        shift = g.name[1:]
        _applio(
            [
                "batch_infer",
                "--input-folder",
                str(g.resolve()),
                "--output-folder",
                str(a.out_dir.resolve()),
                "--pitch",
                shift,
                *_rvc_args(a),
            ],
            {"RIKIYA_F0_SCALE": "1", "RIKIYA_F0_TARGET": "0"},
        )
        print("converted", g.name, len(list(g.glob("*.wav"))), "lines", flush=True)
