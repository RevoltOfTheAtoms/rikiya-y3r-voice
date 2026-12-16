"""K3's Rikiya voice banks outside cutscenes: talk scenes, minigames and the gv voice sets. Needs cricodecs.

A bank is a cue file <bank>.acb (in data/sound.par) and, for most banks, a stream file <bank>.awb (in data/stream,
or for gv_* banks in data/gv_files.cpk). The cue file holds audio too: the first ~1.4 s of every streamed line (a
prefetch the game plays while the stream loads) and whole short lines. All of it has to be replaced, or the game
plays the original voice at the start of every line.

talk-export OUT_DIR       decode every line: streamed lines to <bank>_<n>.wav (n counts from 1), lines held only in
                          the cue file to <bank>_m<id>.wav
talk-pack CONV_DIR OUT    rebuild the banks with the converted lines (<line>_output.wav): stream files to OUT (gv
                          stream files to --gv-dir), cue files to --sound-dir. Each line keeps the original's
                          sample count, sample rate and loudness, so timing and lip sync stay the same.
"""

import argparse
import functools
import hashlib
import io
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

from . import config
from .audio import fit_length, load_mono, resample, rms
from .formats import HCA_DELAY, decode, hca_config_like, hca_header_size, parc_read_all

SOUND_PAR = config.K3_DATA / "sound.par"
GV_FILES = config.K3_DATA / "gv_files.cpk"
BATTLE = ("gv_fighter_rikiya", "gv_enemy_rikiya")  # the battle-voice mod's banks
MEMORY, PREFETCH = 0, 2  # WaveformTable "Streaming": 0 = only in the cue file, 1 = stream, 2 = stream + prefetch


def fit_line(y: np.ndarray, ysr: int, orig: np.ndarray, osr: int) -> np.ndarray:
    """Converted line at the original's rate, length and RMS, peak <= 0.98, pre-shifted for the encoder delay."""
    y = fit_length(resample(y, ysr, osr), len(orig))
    y = y * rms(orig) / rms(y)
    y /= max(1, np.abs(y).max() / 0.98)
    return np.r_[y[HCA_DELAY:], np.zeros(HCA_DELAY)]


def cue_sheets() -> dict[str, bytes]:
    """Every Rikiya cue file this pipeline rebuilds, decompressed, by bank name (speech_/minig_/gv_..._rikiya)."""
    found = parc_read_all(
        SOUND_PAR,
        lambda n: n.startswith(("speech_", "minig_", "gv_")) and n.endswith("rikiya.acb") and n[:-4] not in BATTLE,
    )
    if not found:
        sys.exit(f"no Rikiya cue files in {SOUND_PAR}")
    return {n[:-4]: b for n, b in sorted(found.items())}


@functools.cache
def gv_archive(cc):
    return cc.cpk.load(str(GV_FILES))


def stream_file(cc, bank: str):
    """The bank's stream file as a cricodecs Awb, or None if it has none."""
    src = config.K3_STREAM / f"{bank}.awb"
    if src.exists():
        return cc.awb.load(str(src))
    if bank.startswith("gv_"):
        gv = gv_archive(cc)
        for i, e in enumerate(gv.files):
            if e.filename == f"{bank}.awb":
                return cc.awb.Awb.load_bytes(gv.file_bytes(i))
    return None


def waveforms(cc, acb: bytes) -> list[dict]:
    t = cc.utf.Utf.load_bytes(acb)
    w = cc.utf.Utf.load_bytes(t.data(0, "WaveformTable"))
    return [w.row(i) for i in range(w.row_count)]


def memory_bank(cc, acb: bytes):
    """The cue file's own audio, or None if it holds none (banks whose lines are all streamed without a prefetch)."""
    data = cc.utf.Utf.load_bytes(acb).data(0, "AwbFile")
    return cc.awb.Awb.load_bytes(data) if data else None


def decode_hca(cc, hca: bytes) -> tuple[np.ndarray, int]:
    y, sr = sf.read(io.BytesIO(cc.hca.decode(hca)))
    return (y.mean(1) if y.ndim > 1 else y), sr


def encode_line(cc, orig_hca: bytes, conv: Path) -> bytes:
    """The converted line as HCA with the original's sample count, rate, loudness and block size."""
    orig, osr = decode_hca(cc, orig_hca)
    y, ysr = load_mono(conv)
    b = io.BytesIO()
    sf.write(b, fit_line(y, ysr, orig, osr), osr, format="WAV", subtype="PCM_16")
    return cc.hca.encode(b.getvalue(), hca_config_like(orig_hca, osr, 1))


def patch_cue_sheet(cc, acb: bytes, bank: str, awb, awb_bytes: bytes | None, conv_dir: Path, missing: list) -> bytes:
    """Cue file whose own audio matches the new stream file: prefetches are the new streams' first bytes, lines held
    only in the cue file are the converted lines, and the stream hash is the new file's MD5."""
    t = cc.utf.Utf.load_bytes(acb)
    mem = memory_bank(cc, acb)
    for w in waveforms(cc, acb) if mem else []:
        i = mem.find_index_by_wave_id(w["MemoryAwbId"])
        if i is None:
            continue
        old = mem.file_bytes(i)
        if w["Streaming"] == PREFETCH:
            new = awb.file_bytes(awb.find_index_by_wave_id(w["StreamAwbId"]))[: len(old)]
            if hca_header_size(new) != hca_header_size(old):
                raise ValueError(f"{bank}: new HCA header size differs; the prefetch would not line up with the stream")
        elif w["Streaming"] == MEMORY:
            f = conv_dir / f"{bank}_m{w['MemoryAwbId']}_output.wav"
            if not f.exists():
                missing.append(f.name)
                continue
            new = encode_line(cc, old, f)
        else:
            continue
        mem.replace_bytes(i, new)
    if mem:
        t.set(0, "AwbFile", mem.save_bytes())
    if awb_bytes is not None and t.data(0, "StreamAwbHash")[:4] == b"@UTF":  # banks of whole lines have no table
        h = cc.utf.Utf.load_bytes(t.data(0, "StreamAwbHash"))
        h.set(0, "Hash", hashlib.md5(awb_bytes).digest())
        t.set(0, "StreamAwbHash", h.build())
    return t.build()


def export_main(argv=None):
    p = argparse.ArgumentParser(description="Decode every Rikiya talk line to OUT_DIR.")
    p.add_argument("out_dir", type=Path)
    a = p.parse_args(argv)
    import cricodecs as cc

    a.out_dir.mkdir(parents=True, exist_ok=True)
    n = 0
    for bank, acb in cue_sheets().items():
        src = config.K3_STREAM / f"{bank}.awb"
        if src.exists():
            for i in range(cc.awb.load(str(src)).file_count):
                decode(src, a.out_dir / f"{bank}_{i + 1}.wav", subsong=i + 1)  # vgmstream: the decoder the sets used
                n += 1
        elif (awb := stream_file(cc, bank)) is not None:
            for i in range(awb.file_count):
                y, sr = decode_hca(cc, awb.file_bytes(i))
                sf.write(a.out_dir / f"{bank}_{i + 1}.wav", y, sr, subtype="PCM_16")
                n += 1
        mem = memory_bank(cc, acb)
        for w in waveforms(cc, acb) if mem else []:
            if w["Streaming"] == MEMORY:
                y, sr = decode_hca(cc, mem.file_bytes(mem.find_index_by_wave_id(w["MemoryAwbId"])))
                sf.write(a.out_dir / f"{bank}_m{w['MemoryAwbId']}.wav", y, sr, subtype="PCM_16")
                n += 1
    print("lines", n)


def pack_main(argv=None):
    p = argparse.ArgumentParser(description="Rebuild the talk banks (stream and cue files) with the converted lines.")
    p.add_argument("conv_dir", type=Path)
    p.add_argument("out_dir", type=Path, help="stream files (the mod's stream folder)")
    p.add_argument("--sound-dir", type=Path, help="cue files (the mod's sound folder; default: OUT_DIR/../sound)")
    p.add_argument("--gv-dir", type=Path, help="gv stream files (default: OUT_DIR/../gv_files)")
    p.add_argument(
        "--allow-missing", action="store_true", help="keep the original audio for lines with no converted file"
    )
    a = p.parse_args(argv)
    import cricodecs as cc

    sound_dir = a.sound_dir or a.out_dir.parent / "sound"
    gv_dir = a.gv_dir or a.out_dir.parent / "gv_files"
    for d in (a.out_dir, sound_dir, gv_dir):
        d.mkdir(parents=True, exist_ok=True)
    n_banks, n_lines, missing = 0, 0, []
    for bank, acb in cue_sheets().items():
        awb, awb_bytes = stream_file(cc, bank), None
        if awb is None and not any(w["Streaming"] == MEMORY for w in waveforms(cc, acb)):
            continue  # no audio to replace
        if awb is not None:
            for i in range(awb.file_count):
                f = a.conv_dir / f"{bank}_{i + 1}_output.wav"
                if not f.exists():
                    missing.append(f.name)
                    continue
                awb.replace_bytes(i, encode_line(cc, awb.file_bytes(i), f))
                n_lines += 1
            awb_bytes = awb.save_bytes()
            in_cpk = not (config.K3_STREAM / f"{bank}.awb").exists()
            ((gv_dir if in_cpk else a.out_dir) / f"{bank}.awb").write_bytes(awb_bytes)
        before = len(missing)
        (sound_dir / f"{bank}.acb").write_bytes(patch_cue_sheet(cc, acb, bank, awb, awb_bytes, a.conv_dir, missing))
        n_lines += sum(w["Streaming"] == MEMORY for w in waveforms(cc, acb)) - (len(missing) - before)
        n_banks += 1
        if missing and not a.allow_missing:
            sys.exit(
                f"{len(missing)} talk lines have no converted file: {', '.join(missing[:5])} (use --allow-missing)"
            )
    if missing:
        print(f"warning: {len(missing)} lines kept the original audio: {', '.join(missing[:5])}", file=sys.stderr)
    print("banks", n_banks, "lines", n_lines, "cue files in", sound_dir)
