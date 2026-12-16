"""Measurements used to judge a set of converted lines. Analysis only: input files are never changed.

Each command takes NAME=DIR (or NAME=GLOB) arguments and prints one row per set. Converted lines are paired with the
K3 actor's line of the same name (timing is identical) where a measure needs it.
"""

import argparse
import glob
import os
from pathlib import Path

import librosa
import numpy as np
from scipy.ndimage import median_filter, uniform_filter1d

from . import config, pitch
from .audio import load_mono, rms_db
from .batch import source_name
from .onset import onsets

SR = 32000  # analysis rate; copies only


def load(path) -> np.ndarray:
    y, sr = load_mono(path)
    return librosa.resample(y, orig_sr=sr, target_sr=SR)


def sets(args: list[str]) -> list[tuple[str, list[str]]]:
    out = []
    for arg in args:
        name, d = arg.split("=", 1)
        out.append((name, sorted(glob.glob(d + "/*.wav") if os.path.isdir(d) else glob.glob(d))))
    return out


def nanmedian(v) -> float:
    v = np.asarray(v, float)
    return float(np.nanmedian(v)) if np.isfinite(v).any() else float("nan")


# --- added hiss ----------------------------------------------------------------------------------------------------


def bands(y: np.ndarray):
    S = np.abs(librosa.stft(y, n_fft=1024, hop_length=320)) ** 2
    fr = librosa.fft_frequencies(sr=SR, n_fft=1024)

    def db(m):
        return 10 * np.log10(S[m].sum(0) + 1e-12)

    return db(fr < 2000), db((fr > 4000) & (fr < 12000)), db(np.ones_like(fr, bool))


def added_hiss(actor: np.ndarray, conv: np.ndarray) -> tuple[int, int, float]:
    """(added-hiss frames, audible frames, vowel sizzle dB).

    A frame has ADDED hiss when the converted 4-12 kHz band, relative to its own 0-2 kHz voice level, is > 6 dB above
    the actor's at the same moment and the frame is audible. Sizzle = 4-12 kHz vs 0-2 kHz on voiced frames.
    """
    n = min(len(actor), len(conv))
    la, ha, ta = bands(actor[:n])
    lc, hc, tc = bands(conv[:n])
    aud = tc > tc.max() - 35
    ra = ha - np.median(la[ta > ta.max() - 35])
    rc = hc - np.median(lc[aud])
    add = aud & (rc - ra > 6) & (hc > tc.max() - 30)
    v = aud & (lc > hc + 10)
    return int(add.sum()), int(aud.sum()), float(np.median(hc[v] - lc[v])) if v.sum() > 3 else float("nan")


def hiss_main(argv=None):
    p = argparse.ArgumentParser(description="Hiss the conversion adds, compared with the K3 actor's line.")
    p.add_argument("src_dir")
    p.add_argument("sets", nargs="+", metavar="NAME=DIR")
    a = p.parse_args(argv)
    for name, files in sets(a.sets):
        added = speech = 0
        sizzle, per = [], []
        for f in files:
            s = os.path.join(a.src_dir, source_name(os.path.basename(f)))
            if not os.path.exists(s):
                continue
            actor, conv = load(s), load(f)
            if min(len(actor), len(conv)) < 0.3 * SR:
                continue
            ad, au, sz = added_hiss(actor, conv)
            added, speech = added + ad, speech + au
            sizzle.append(sz)
            per.append((ad / max(au, 1), os.path.basename(f)))
        if not speech:
            print(f"{name:<18} no paired lines")
            continue
        worst = ", ".join(f"{b[:-11][-12:]} {r:.0%}" for r, b in sorted(per, reverse=True)[:3])
        print(
            f"{name:<18} added hiss {added / speech:5.1%} of speech | "
            f"sizzle on vowels {nanmedian(sizzle):6.1f} dB | worst: {worst}"
        )


# --- naturalness ---------------------------------------------------------------------------------------------------


def rise(e: np.ndarray, idx: list[int]) -> list[float]:
    """Biggest 10 ms loudness rise within +-20 ms of each index (5 ms frames)."""
    return [max(e[j] - e[j - 2] for j in range(max(2, i - 4), min(len(e), i + 5))) for i in idx]


def natural_stats(y: np.ndarray):
    """(wobble st, crest dB, range dB, floor dB, pumping dB) of one line; NaN where not measurable."""
    f0 = pitch.f0(y, SR)
    st = 12 * np.log2(np.where(f0 > 0, f0, np.nan))
    v = ~np.isnan(st)
    res = []
    for s, e in zip(*[np.where(np.diff(np.r_[0, v.astype(int), 0]) == k)[0] for k in (1, -1)], strict=True):
        if e - s >= 10:
            seg = st[s:e]
            res += list(seg - uniform_filter1d(seg, 5))
    e20, e10 = rms_db(y, int(SR * 0.02)), rms_db(y, int(SR * 0.01))
    gap = e10 < e10.max() - 40
    sp = e20 > e20.max() - 30
    body = y[np.abs(y) > 0.01 * np.abs(y).max()]
    crest = 20 * np.log10(np.abs(y).max() / (np.sqrt(np.mean(body**2)) + 1e-9))
    dg = np.abs(np.diff(e10))[gap[1:] & gap[:-1]]
    return (
        np.std(res) if len(res) > 20 else np.nan,
        crest,
        np.std(e20[sp]),
        np.median(e10[gap]) - e10.max() if gap.sum() > 5 else np.nan,
        np.median(dg) if len(dg) > 5 else np.nan,
    )


def natural_main(argv=None):
    p = argparse.ArgumentParser(
        description="'Sounds AI' measures: pitch wobble, word-start attack vs the actor, crest, loudness range, "
        "gap floor and pumping. NAME=DIR pairs with SRC_DIR by file name; NAME=GLOB is unpaired."
    )
    p.add_argument("src_dir")
    p.add_argument("sets", nargs="+", metavar="NAME=DIR_or_GLOB")
    a = p.parse_args(argv)
    for name, files in sets(a.sets):
        rows, att = [], []
        for f in files:
            y = load(f)
            if len(y) < 0.3 * SR:
                continue
            rows.append(natural_stats(y))
            s = os.path.join(a.src_dir, source_name(os.path.basename(f)))
            if os.path.exists(s):
                actor = load(s)[: len(y)]
                ea, ey = rms_db(actor, int(SR * 0.005)), rms_db(y, int(SR * 0.005))
                on = [i for i in onsets(ea) if i < len(ey)]
                att += list(np.array(rise(ey, on)) - np.array(rise(ea, on)))
        if not rows:
            print(f"{name:<16} no lines")
            continue
        m = [nanmedian(c) for c in np.array(rows, float).T]
        print(
            f"{name:<16} {len(rows):3d} lines | wobble {m[0]:.2f} st | attack vs actor {nanmedian(att):+5.1f} dB | "
            f"crest {m[1]:4.1f} dB | range {m[2]:4.1f} dB | floor {m[3]:6.1f} dB | pumping {m[4]:4.2f} dB"
        )


# --- shout ring ----------------------------------------------------------------------------------------------------


def shout_stats(y: np.ndarray, sr: int):
    """(buzz, stray tones/frame, fixed ring dB, shout frames) on frames > 220 Hz within 10 dB of the peak, or None.

    buzz  = share of 2-8 kHz energy on the harmonics (too clean a top sounds metallic)
    stray = spectral peaks in 1-8 kHz off the harmonics, per frame (ringing tones)
    ring  = highest peak (1-10 kHz) of the mean whitened spectrum: a tone that stays put while the pitch moves
    """
    if len(y) < 0.3 * sr:
        return None
    f0 = pitch.f0(y, sr)
    hop = sr // 100
    S = np.abs(librosa.stft(y, n_fft=4096, hop_length=hop)) ** 2
    fr = librosa.fft_frequencies(sr=sr, n_fft=4096)
    n = min(S.shape[1], len(f0))
    S, f0 = S[:, :n], f0[:n]
    tot = 10 * np.log10(S.sum(0) + 1e-12)
    sh = (f0 > 220) & (tot > tot.max() - 10)
    if sh.sum() < 5:
        return None
    b, b1 = (fr > 2000) & (fr < 8000), (fr > 1000) & (fr < 8000)
    buzz, stray, flat = [], [], []
    for t in np.where(sh)[0]:
        pw = S[:, t]
        h = fr / f0[t]
        on = np.abs(h - np.round(h)) * f0[t] < 0.15 * f0[t]
        buzz.append(pw[b & on].sum() / pw[b].sum())
        L = 10 * np.log10(pw + 1e-12)
        pk = (median_filter(L, 31) + 10 < L) & (np.roll(L, 1) <= L) & (np.roll(L, -1) <= L) & b1
        stray.append((pk & (np.abs(h - np.round(h)) > 0.25)).sum())
        flat.append(L - uniform_filter1d(L, 61))
    m = np.mean(flat, 0)
    return float(np.mean(buzz)), float(np.mean(stray)), float(m[(fr > 1000) & (fr < 10000)].max()), int(sh.sum())


def shout_main(argv=None):
    p = argparse.ArgumentParser(description="Metallic ringing on shouts: buzz, stray tones, fixed ring.")
    p.add_argument("sets", nargs="+", metavar="NAME=DIR_or_GLOB")
    a = p.parse_args(argv)
    for name, files in sets(a.sets):
        rs = [r for r in (shout_stats(*load_mono(f)) for f in files) if r]
        if not rs:
            print(f"{name:<20} no lines with shouts")
            continue
        x = np.array(rs)
        w = x[:, 3]
        print(
            f"{name:<20} {len(rs):3d} lines with shouts ({int(w.sum())} frames) | "
            f"buzz {np.average(x[:, 0], weights=w):.2f} | "
            f"stray tones/frame {np.average(x[:, 1], weights=w):4.1f} | fixed ring {np.median(x[:, 2]):4.1f} dB"
        )


# --- voice match ---------------------------------------------------------------------------------------------------


def coverage_main(argv=None):
    """Every Rikiya line the game can load, as the installed mods leave it: which still play the original voice.

    Checks Rikiya's segments in the cutscene mixes (data/stream/auth_<scene>.awb, scenes from the segment list), the
    stream files (data/stream and gv_files.cpk, *rikiya*.awb) and the audio held in cue files (data/sound.par,
    *rikiya*.acb: prefetches and whole lines). A file of the same name in a mod folder replaces the game's. A line
    counts as original when it decodes to the game's own samples up to re-encoding noise (difference < -20 dB).
    Exit status 1 if any is.
    """
    import io

    import cricodecs as cc
    import soundfile as sf

    from .cutscene import read_segments
    from .formats import parc_read_all

    p = argparse.ArgumentParser(description=coverage_main.__doc__.splitlines()[0])
    p.add_argument("--segments", type=Path, default=config.WORK / "k3_segments_v3.tsv", help="Rikiya cutscene lines")
    p.add_argument("--mods", type=Path, default=config.K3_DIR / "runtime/media/mods")
    p.add_argument(
        "--skip", nargs="*", default=["gv_fighter_rikiya", "gv_enemy_rikiya"], help="banks left to other mods"
    )
    a = p.parse_args(argv)
    mod_files = {}
    for f in sorted(a.mods.glob("*/**/*")):
        if f.is_file() and not f.parent.name.endswith(("_en", "_zh")):  # Japanese voice only
            mod_files.setdefault(f.name, f)

    def override(name: str) -> bytes | None:
        return mod_files[name].read_bytes() if name in mod_files else None

    def pcm(hca: bytes) -> tuple[np.ndarray, int]:
        y, sr = sf.read(io.BytesIO(cc.hca.decode(hca)))
        return (y if y.ndim == 1 else y.mean(1)), sr

    def close(u: np.ndarray, v: np.ndarray) -> bool:
        """Unchanged up to re-encoding: the difference is more than 20 dB below the original."""
        n = min(len(u), len(v))
        d, o = np.sqrt(np.mean((u[:n] - v[:n]) ** 2)), np.sqrt(np.mean(u[:n] ** 2))
        return n > 0 and d < 0.1 * o

    def originals(orig: list[bytes], new: list[bytes]) -> int:
        return sum(o == m or close(pcm(o)[0], pcm(m)[0]) for o, m in zip(orig, new, strict=True))

    def entries(awb) -> list[bytes]:
        return [awb.file_bytes(i) for i in range(awb.file_count)]

    def awb_row(name: str, kind: str, orig_bytes: bytes):
        mod = override(name)
        orig = entries(cc.awb.Awb.load_bytes(orig_bytes))
        new = entries(cc.awb.Awb.load_bytes(mod)) if mod else orig
        rows.append((name, kind, len(orig), originals(orig, new)))

    rows = []
    for scene, segs in sorted(read_segments(a.segments).items()):
        name = f"auth_{scene}.awb"
        mod = override(name)
        (x, sr), y = pcm(cc.awb.load(str(config.K3_STREAM / name)).file_bytes(0)), None
        if mod:
            y = pcm(cc.awb.Awb.load_bytes(mod).file_bytes(0))[0]
        left = sum(y is None or close(x[int(s * sr) : int(e * sr)], y[int(s * sr) : int(e * sr)]) for s, e in segs)
        rows.append((name, "cutscene", len(segs), left))
    for f in sorted(config.K3_STREAM.glob("*rikiya*.awb")):
        if f.stem not in a.skip and not f.name.startswith("auth_"):
            awb_row(f.name, "stream", f.read_bytes())
    gv = cc.cpk.load(str(config.K3_DATA / "gv_files.cpk"))
    for i, e in enumerate(gv.files):
        if "rikiya" in e.filename and e.filename[:-4] not in a.skip:
            awb_row(e.filename, "gv stream", gv.file_bytes(i))
    cues = parc_read_all(config.K3_DATA / "sound.par", lambda n: "rikiya" in n and n.endswith(".acb"))
    for name, acb in sorted(cues.items()):
        t = cc.utf.Utf.load_bytes(acb)
        if name[:-4] in a.skip or t.find_column("AwbFile") is None or not t.data(0, "AwbFile"):
            continue  # left to another mod, or no audio of its own
        mod = override(name)
        orig = entries(cc.awb.Awb.load_bytes(t.data(0, "AwbFile")))
        new = entries(cc.awb.Awb.load_bytes(cc.utf.Utf.load_bytes(mod).data(0, "AwbFile"))) if mod else orig
        rows.append((name, "cue file", len(orig), originals(orig, new)))
    print(f"{'file':44s} {'kind':9s} {'lines':>6s} {'original':>8s}")
    for name, kind, n, o in rows:
        if o:
            print(f"{name:44s} {kind:9s} {n:6d} {o:8d}")
    total, left = sum(r[2] for r in rows), sum(r[3] for r in rows)
    clean = sum(r[3] == 0 for r in rows)
    print(f"{len(rows)} files, {total} lines, {left} still original ({clean} files clean)")
    raise SystemExit(1 if left else 0)


def vmatch_main(argv=None):
    p = argparse.ArgumentParser(
        description="Voice match: mean cosine of each line's speaker embedding to the reference centroid."
    )
    p.add_argument("sets", nargs="+", metavar="NAME=DIR_or_GLOB")
    p.add_argument("--ref-dir", type=Path, default=config.RIKIYA_REF_DIR)
    a = p.parse_args(argv)
    from resemblyzer import VoiceEncoder

    enc = VoiceEncoder(verbose=False)

    def emb(f):
        y = librosa.load(f, sr=16000)[0]
        return enc.embed_utterance(y) if len(y) > 8000 else None

    refs = [e for e in map(emb, sorted(a.ref_dir.glob("*.wav"))) if e is not None]
    if not refs:
        raise SystemExit(f"no reference lines in {a.ref_dir}")
    ref = np.mean(refs, 0)
    ref /= np.linalg.norm(ref)
    for name, files in sets(a.sets):
        s = [e @ ref for e in map(emb, files) if e is not None]
        if not s:
            print(f"{name:16s} no lines")
            continue
        print(f"{name:16s} {len(s)} lines | voice match {np.mean(s):.3f} | worst 10% {np.percentile(s, 10):.3f}")
