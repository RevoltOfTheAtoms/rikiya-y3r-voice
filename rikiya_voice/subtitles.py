"""Read K3's official cutscene subtitles from db.bis.<lang>.par/auth.bin.

auth.bin is an ARMP v2 table of per-scene subtables. Each row: f32 start and end (30 fps frames), a text index and a
speaker id (148 = Rikiya). Output TSV: scene, start frame, end frame, speaker, text.
"""

import argparse
import struct

from . import config
from .formats import parc_read


def read_auth(b: bytes):
    """Yield (scene, start_frame, end_frame, speaker, text) from an auth.bin ARMP table."""
    if b[:4] != b"armp":
        raise ValueError("auth.bin is not an ARMP table")

    def u32(o):
        return struct.unpack_from("<I", b, o)[0]

    def cstr(o):
        return b[o : b.index(b"\0", o)].decode("utf8")

    main = u32(0x10)
    for i in range(u32(main)):
        scene = cstr(u32(u32(main + 0x10) + 4 * i))
        t = struct.unpack_from("<Q", b, u32(u32(main + 0x1C) + 4 * i))[0]
        if not t:
            continue
        texts, meta = u32(t + 0x24), u32(t + 0x48)
        cols = {c: struct.unpack_from("<2i", b, meta + 16 * c) for c in range(u32(t + 4))}
        # column layout this reader expects: 1, 2 = f32 start/end, 4 = text index, 8 = u16 speaker
        if not (cols[1] == (10, 0) and cols[2] == (10, 4) and cols[4][0] == 12 and cols[8][0] == 3):
            raise ValueError(f"{scene}: unexpected subtitle column layout {cols}")
        for r in range(u32(t)):
            row = u32(u32(t + 0x1C) + 4 * r)
            ti = struct.unpack_from("<Q", b, row + cols[4][1])[0]
            if not ti:
                continue
            text = cstr(u32(texts + 4 * ti)).replace("\n", " / ")
            start, end = struct.unpack_from("<2f", b, row)
            yield scene, start, end, struct.unpack_from("<H", b, row + cols[8][1])[0], text


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("lang", help="subtitle language code in the file name, e.g. j or e")
    p.add_argument("out_tsv")
    a = p.parse_args(argv)
    b = parc_read(config.K3_DATA / f"db.bis.{a.lang}.par", "auth.bin")
    n = 0
    with open(a.out_tsv, "w", encoding="utf8") as out:
        for scene, s, e, spk, text in read_auth(b):
            out.write(f"{scene}\t{s:.0f}\t{e:.0f}\t{spk}\t{text}\n")
            n += 1
    print("subtitle lines", n)
