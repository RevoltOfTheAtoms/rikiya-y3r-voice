"""Cutscene build. Conversion runs between export and pack.

cut-export SEGMENTS WORK          decode each scene's 6-channel audio, cut Rikiya's center-channel segments to WORK/seg
cut-pack   SEGMENTS WORK CONV OUT splice converted segments into the center channel, encode 6-channel HCA, write AWB
cut-mix    SEGMENTS WORK CONV SCENE OUT.wav   the same splice as a stereo listening copy, no encode
Only the center channel changes, and only inside his segments: other voices, music and effects stay untouched.
"""

import argparse
import collections
import io
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

from . import config
from .audio import fit_length, load_mono, resample, rms, write_wav
from .formats import HCA_DELAY, decode, hca_config_like
from .tsv import read_tsv

PAD = 0.03  # s of context around each segment; also the crossfade length
CENTER = 2
PEAK = 0.999


def read_segments(path) -> dict[str, list[tuple[float, float]]]:
    segs = collections.defaultdict(list)
    for sc, a, b, *_ in read_tsv(path):
        segs[sc].append((float(a), float(b)))
    return {sc: sorted(v) for sc, v in segs.items()}


def load_scene(work: Path, scene: str) -> tuple[np.ndarray, int]:
    full = work / "full" / f"{scene}.wav"
    if not full.exists():
        full.parent.mkdir(parents=True, exist_ok=True)
        decode(config.K3_STREAM / f"auth_{scene}.awb", full)
    x, sr = sf.read(full)
    if x.ndim < 2 or x.shape[1] <= CENTER:
        raise ValueError(f"{scene}: expected multichannel scene audio with a center channel, got shape {x.shape}")
    return x, sr


def span(a: float, b: float, sr: int) -> slice:
    return slice(int(max(0, a - PAD) * sr), int((b + PAD) * sr))


def crossfade(orig: np.ndarray, new: np.ndarray, sr: int) -> np.ndarray:
    """Replace orig with new, with linear fades of PAD seconds (shorter for very short segments)."""
    f = min(int(PAD * sr), len(orig) // 2)
    w = np.ones(len(orig))
    if f:
        w[:f] = np.linspace(0, 1, f)
        w[-f:] = np.linspace(1, 0, f)
    return orig * (1 - w) + new * w


def splice(center: np.ndarray, sr: int, spans, conv_dir: Path, scene: str, allow_missing: bool, skip=()) -> np.ndarray:
    """Center channel with each converted segment level-matched to the original and crossfaded in."""
    c = center.copy()
    for i, (a, b) in enumerate(spans):
        if i in skip:
            continue
        s = span(a, b, sr)
        seg = c[s].copy()
        f = conv_dir / f"{scene}__{i:03d}_output.wav"
        if not f.exists():
            if not allow_missing:
                sys.exit(f"missing converted segment {f} (use --allow-missing to keep the original)")
            print(f"warning: {f.name} missing, original kept", file=sys.stderr)
            continue
        y, ys = load_mono(f)
        y = fit_length(resample(y, ys, sr), len(seg))
        y *= rms(seg) / rms(y)
        mixed = crossfade(seg, y, sr)
        for _ in range(5):  # headroom: scale only the converted line, never the rest of the scene
            peak = np.abs(mixed).max()
            if peak <= PEAK:
                break
            y *= PEAK / peak
            mixed = crossfade(seg, y, sr)
        c[s] = mixed
    return c


def lr_stems(work: Path, scene: str, i: int) -> tuple[Path, Path] | None:
    """Separated voice and rest of the front L/R for a segment where Rikiya is not on the center channel."""
    v, r = (work / "lr" / f"{scene}__{i:03d}_{k}.wav" for k in ("vocals", "inst"))
    return (v, r) if v.exists() and r.exists() else None


def splice_lr(x: np.ndarray, sr: int, spans, work: Path, conv_dir: Path, scene: str) -> list[int]:
    """In segments with L/R stems, replace the front L/R with the rest of the mix plus the converted line, at the
    original voice's level in each channel. Returns the segments done."""
    done = []
    for i, (a, b) in enumerate(spans):
        stems = lr_stems(work, scene, i)
        if stems is None:
            continue
        s = span(a, b, sr)
        (voc, vsr), (rest, rsr) = sf.read(stems[0]), sf.read(stems[1])
        if vsr != sr or rsr != sr or len(voc) != s.stop - s.start:
            raise ValueError(f"{scene}__{i:03d}: L/R stems must be {sr} Hz and cover the segment window")
        y, ys = load_mono(conv_dir / f"{scene}__{i:03d}_output.wav")
        y = fit_length(resample(y, ys, sr), len(voc))
        for ch in (0, 1):
            line = y * rms(voc[:, ch]) / rms(y)
            line /= max(1, np.abs(rest[:, ch] + line).max() / PEAK)  # headroom: scale only the line
            x[s, ch] = crossfade(x[s, ch], rest[:, ch] + line, sr)
        done.append(i)
    return done


def keep_original(new: np.ndarray, orig: np.ndarray, sr: int, keeps) -> np.ndarray:
    """new with the original audio back in each (a, b) range: another voice inside one of Rikiya's segments, such as
    an unsubtitled reply. Crossfaded like a segment."""
    c = new.copy()
    for a, b in keeps:
        s = span(a, b, sr)
        c[s] = crossfade(c[s], orig[s], sr)
    return c


def export_main(argv=None):
    p = argparse.ArgumentParser(description="Cut Rikiya's center-channel segments to WORK/seg.")
    p.add_argument("segments")
    p.add_argument("work", type=Path)
    a = p.parse_args(argv)
    segs = read_segments(a.segments)
    (a.work / "seg").mkdir(parents=True, exist_ok=True)
    for sc, spans in segs.items():
        x, sr = load_scene(a.work, sc)
        for i, (s, e) in enumerate(spans):
            sf.write(a.work / "seg" / f"{sc}__{i:03d}.wav", x[span(s, e, sr), CENTER], sr)
    print("scenes", len(segs), "segments", sum(map(len, segs.values())))


def pack_main(argv=None):
    p = argparse.ArgumentParser(description="Splice converted segments in and write the scene AWBs.")
    p.add_argument("segments")
    p.add_argument("work", type=Path)
    p.add_argument("conv_dir", type=Path)
    p.add_argument("out_dir", type=Path)
    p.add_argument("--allow-missing", action="store_true")
    p.add_argument("--keep", help="TSV of scene, start, end: ranges inside segments that keep the original audio")
    a = p.parse_args(argv)
    import cricodecs as cc

    keeps = read_segments(a.keep) if a.keep else {}
    a.out_dir.mkdir(parents=True, exist_ok=True)
    for sc, spans in read_segments(a.segments).items():
        x0, sr = load_scene(a.work, sc)
        x = x0.copy()
        lr = splice_lr(x, sr, spans, a.work, a.conv_dir, sc)
        x[:, CENTER] = splice(x[:, CENTER], sr, spans, a.conv_dir, sc, a.allow_missing, skip=lr)
        for ch in (0, 1, CENTER):
            x[:, ch] = keep_original(x[:, ch], x0[:, ch], sr, keeps.get(sc, []))
        x = np.r_[x[HCA_DELAY:], np.zeros((HCA_DELAY, x.shape[1]))]
        b = io.BytesIO()
        sf.write(b, x, sr, format="WAV", subtype="PCM_16")
        awb = cc.awb.load(str(config.K3_STREAM / f"auth_{sc}.awb"))
        if awb.file_count != 1:
            raise ValueError(f"{sc}: expected 1 stream in the AWB, found {awb.file_count}")
        awb.replace_bytes(0, cc.hca.encode(b.getvalue(), hca_config_like(awb.file_bytes(0), sr, x.shape[1])))
        awb.save(str(a.out_dir / f"auth_{sc}.awb"))
        print("packed", sc, flush=True)


def mix_main(argv=None):
    p = argparse.ArgumentParser(
        description="Stereo listening copy of one spliced scene (L+0.707C+0.707Ls, R+0.707C+0.707Rs)."
    )
    p.add_argument("segments")
    p.add_argument("work", type=Path)
    p.add_argument("conv_dir", type=Path)
    p.add_argument("scene")
    p.add_argument("out_wav")
    a = p.parse_args(argv)
    spans = read_segments(a.segments).get(a.scene)
    if not spans:
        sys.exit(f"no segments for scene {a.scene}")
    x, sr = load_scene(a.work, a.scene)
    if x.shape[1] < 6:
        sys.exit(f"{a.scene}: the fold-down needs 6 channels, got {x.shape[1]}")
    c = splice(x[:, CENTER], sr, spans, a.conv_dir, a.scene, allow_missing=False)
    st = np.stack([x[:, 0] + 0.707 * c + 0.707 * x[:, 4], x[:, 1] + 0.707 * c + 0.707 * x[:, 5]], 1)
    write_wav(a.out_wav, st / max(1, np.abs(st).max() / 0.98), sr)
    print("mixed", a.scene, len(spans), "lines")
