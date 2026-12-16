"""Game file formats: PARC archives (read), HCA encoder settings, and decoding through vgmstream."""

import struct
import subprocess
import zlib
from pathlib import Path

from . import config

# --- PARC (RGG Studio archive) -------------------------------------------------------------------------------------


def parc_entries(path: str | Path) -> list[tuple[str, int, int, int, int]]:
    """(name, flags, size, stored size, offset) for every file in the archive."""
    with open(path, "rb") as f:
        h = f.read(0x20)
        if h[:4] != b"PARC":
            raise ValueError(f"{path}: not a PARC archive")
        nd, _, nf, of = struct.unpack_from(">4I", h, 0x10)
        names = f.read(64 * (nd + nf))
        nm = [names[i * 64 : (i + 1) * 64].split(b"\0")[0].decode("utf8", "replace") for i in range(nd + nf)]
        f.seek(of)
        tab = f.read(32 * nf)
    out = []
    for i in range(nf):
        flag, usz, csz, off, _, hi = struct.unpack_from(">6I", tab, i * 32)
        out.append((nm[nd + i], flag, usz, csz, off | (hi << 32)))
    return out


def parc_read_all(path: str | Path, keep) -> dict[str, bytes]:
    """Decompressed bytes of every file whose name passes keep(name)."""
    out = {}
    with open(path, "rb") as f:
        for n, flag, _, csz, off in parc_entries(path):
            if keep(n):
                f.seek(off)
                b = f.read(csz)
                out[n] = sllz(b) if flag & 0x80000000 else b
    return out


def parc_read(path: str | Path, name: str) -> bytes:
    found = parc_read_all(path, lambda n: n == name)
    if not found:
        raise KeyError(f"{name} not in {path}")
    return found[name]


def sllz(b: bytes) -> bytes:
    """Decompress SLLZ v1 (LZ77) or v2 (chunked zlib)."""
    if b[:4] != b"SLLZ":
        raise ValueError("not SLLZ data")
    size = struct.unpack_from("<I" if b[4] == 0 else ">I", b, 8)[0]
    out = bytearray()
    p = 16
    if b[5] == 2:  # chunks: [3 B BE chunk size, top bit = stored raw][2 B BE size - 1][zlib or raw]
        while p < len(b):
            csz = int.from_bytes(b[p : p + 3], "big")
            raw, csz = csz & 0x800000, csz & 0x7FFFFF
            d = b[p + 5 : p + csz] if raw else zlib.decompress(b[p + 5 : p + csz])
            if len(d) != int.from_bytes(b[p + 3 : p + 5], "big") + 1:
                raise ValueError("SLLZ v2 chunk size mismatch")
            out += d
            p += csz
    elif b[5] == 1:  # flag bits MSB first; 0 = literal, 1 = copy u16 LE: dist (v >> 4) + 1, len (v & 15) + 3
        fl, p, cnt = b[p], p + 1, 8
        while len(out) < size:
            bit = fl & 0x80
            fl = (fl << 1) & 0xFF
            cnt -= 1
            if cnt == 0 and len(out) < size:
                fl, p, cnt = (b[p] if p < len(b) else 0), p + 1, 8
            if bit:
                v = b[p] | b[p + 1] << 8
                p += 2
                for _ in range((v & 15) + 3):
                    out.append(out[-((v >> 4) + 1)])
            else:
                out.append(b[p])
                p += 1
    else:
        raise ValueError(f"unknown SLLZ version {b[5]}")
    if len(out) < size:
        raise ValueError("SLLZ data shorter than its header says")
    return bytes(out[:size])


# --- HCA -----------------------------------------------------------------------------------------------------------


def hca_block_size(hca: bytes) -> int:
    """Block size from the 'comp' chunk (header bytes may have the high bit set as a mask)."""
    head = bytes(x & 0x7F for x in hca[:96])
    p = head.find(b"comp")
    if p < 0:
        raise ValueError("HCA header has no comp chunk")
    return int.from_bytes(hca[p + 4 : p + 6], "big")


def hca_header_size(hca: bytes) -> int:
    return int.from_bytes(hca[6:8], "big")


def hca_config_like(orig_hca: bytes, sr: int, channels: int):
    """Encoder settings matching an original stream: same block size (= bitrate), version 2.0.

    A 1.5x bitrate cutscene stream locked up a cutscene in game. cricodecs 1.2.0's v3.0 encoder outputs garbage
    audio, and the game plays v2.0.
    """
    import cricodecs as cc

    block = hca_block_size(orig_hca)
    cfg = cc.hca.HcaEncodeConfig()
    cfg.sample_rate = sr
    cfg.channel_count = channels
    cfg.version = 0x200
    cfg.bitrate = round(block * 8 * sr / 1024)
    return cfg


HCA_DELAY = 128  # samples the HCA encoder adds at the start; the input is pre-shifted to stay sample-exact


# --- vgmstream -----------------------------------------------------------------------------------------------------


def decode(src: str | Path, out_wav: str | Path, subsong: int | None = None) -> None:
    """Decode a game audio file (AWB, ADX, ...) to WAV; subsong counts from 1. Raises if vgmstream fails."""
    sub = ["-s", str(subsong)] if subsong else []
    r = subprocess.run([str(config.VGMSTREAM), *sub, "-o", str(out_wav), str(src)], capture_output=True, text=True)
    if r.returncode != 0 or not Path(out_wav).exists():
        raise RuntimeError(f"vgmstream failed on {src}: {r.stderr.strip() or r.stdout.strip()}")
