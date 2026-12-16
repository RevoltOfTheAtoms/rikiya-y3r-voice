"""Game formats and the splice/repack maths (no game files needed)."""

import struct
import zlib

import numpy as np
import pytest
import soundfile as sf
from conftest import SR, tone

from rikiya_voice import cutscene
from rikiya_voice.formats import HCA_DELAY, hca_block_size, parc_entries, parc_read, sllz
from rikiya_voice.talk import fit_line


def test_hca_block_size_reads_masked_header():
    head = bytearray(b"HCA\0" + bytes(28))
    head[8:12] = bytes(c | 0x80 for c in b"comp")  # header names may carry the mask bit
    head[12:14] = (0x0180).to_bytes(2, "big")
    assert hca_block_size(bytes(head)) == 0x180


def test_hca_block_size_rejects_missing_comp():
    with pytest.raises(ValueError):
        hca_block_size(b"HCA\0" + bytes(92))


def sllz_v2(data: bytes) -> bytes:
    z = zlib.compress(data)
    chunk = (len(z) + 5).to_bytes(3, "big") + (len(data) - 1).to_bytes(2, "big") + z
    return (
        b"SLLZ" + bytes([0, 2]) + bytes(2) + struct.pack("<I", len(data)) + struct.pack("<I", 16 + len(chunk)) + chunk
    )


def test_sllz_v2_roundtrip():
    data = b"rikiya " * 100
    assert sllz(sllz_v2(data)) == data


def test_sllz_v2_raw_chunk():
    data = b"\xe4\x72 incompressible"
    chunk = ((len(data) + 5) | 0x800000).to_bytes(3, "big") + (len(data) - 1).to_bytes(2, "big") + data
    blob = (
        b"SLLZ" + bytes([0, 2]) + bytes(2) + struct.pack("<I", len(data)) + struct.pack("<I", 16 + len(chunk)) + chunk
    )
    assert sllz(blob) == data


def test_sllz_v1_literals_and_copy():
    # flags 0b0001_0000: three literals 'abc', then a copy of distance 3, length 3 -> 'abcabc'
    copy = ((3 - 1) << 4) | (3 - 3)
    body = bytes([0b00010000]) + b"abc" + struct.pack("<H", copy)
    blob = b"SLLZ" + bytes([0, 1]) + bytes(2) + struct.pack("<I", 6) + struct.pack("<I", 16 + len(body)) + body
    assert sllz(blob) == b"abcabc"


def test_parc_read(tmp_path):
    payload = b"auth table"
    names = b"".ljust(64, b"\0") + b"auth.bin".ljust(64, b"\0")  # one folder, one file
    data_off = 0x20 + len(names) + 32
    head = b"PARC" + bytes(12) + struct.pack(">4I", 1, 0x20, 1, 0x20 + len(names))
    entry = struct.pack(">6I", 0, len(payload), len(payload), data_off, 0, 0) + bytes(8)
    p = tmp_path / "x.par"
    p.write_bytes(head + names + entry + payload)
    assert [e[0] for e in parc_entries(p)] == ["auth.bin"]
    assert parc_read(p, "auth.bin") == payload
    with pytest.raises(KeyError):
        parc_read(p, "missing.bin")


def test_crossfade_handles_segments_shorter_than_two_fades():
    orig, new = np.zeros(100), np.ones(100)  # 2.5 ms at 40 kHz, far shorter than 2 x 30 ms
    out = cutscene.crossfade(orig, new, SR)
    assert out[0] == 0 and out[-1] == 0 and out.max() == 1


def test_splice_changes_only_the_segment_and_keeps_headroom(tmp_path):
    center = tone(200, 2.0, 0.5)
    spans = [(0.5, 1.0)]
    loud = tone(300, 0.56, 0.9) + tone(5, 0.56, 0.9)  # converted line that would clip when level-matched
    sf.write(tmp_path / "sc__000_output.wav", loud, SR, subtype="FLOAT")
    out = cutscene.splice(center, SR, spans, tmp_path, "sc", allow_missing=False)
    s = cutscene.span(*spans[0], SR)
    np.testing.assert_array_equal(out[: s.start], center[: s.start])
    np.testing.assert_array_equal(out[s.stop :], center[s.stop :])
    assert np.abs(out[s]).max() <= cutscene.PEAK + 1e-9
    assert not np.allclose(out[s], center[s])


def test_splice_lr_swaps_the_voice_and_keeps_the_rest(tmp_path):
    spans = [(0.5, 1.0)]
    s = cutscene.span(*spans[0], SR)
    n = s.stop - s.start
    rest, voice = (
        np.c_[tone(100, n / SR, 0.1), tone(150, n / SR, 0.1)],
        np.c_[tone(300, n / SR, 0.2), tone(300, n / SR, 0.1)],
    )
    x = np.zeros((2 * SR, 6))
    x[s, :2] = rest + voice
    (tmp_path / "lr").mkdir()
    sf.write(tmp_path / "lr" / "sc__000_vocals.wav", voice, SR, subtype="FLOAT")
    sf.write(tmp_path / "lr" / "sc__000_inst.wav", rest, SR, subtype="FLOAT")
    sf.write(tmp_path / "sc__000_output.wav", tone(400, n / SR, 0.5), SR, subtype="FLOAT")
    orig = x.copy()
    assert cutscene.splice_lr(x, SR, spans, tmp_path, tmp_path, "sc") == [0]
    np.testing.assert_array_equal(x[: s.start], orig[: s.start])
    np.testing.assert_array_equal(x[:, 2:], orig[:, 2:])
    f = int(cutscene.PAD * SR)
    mid = slice(s.start + f, s.stop - f)
    line = x[mid, :2] - orig[mid, :2] + voice[f : n - f]  # what replaced the original voice
    np.testing.assert_allclose(np.sqrt(np.mean(line**2, 0)), np.sqrt(np.mean(voice**2, 0)), rtol=0.05)


def test_splice_missing_file_is_an_error(tmp_path):
    with pytest.raises(SystemExit):
        cutscene.splice(np.zeros(SR), SR, [(0.1, 0.2)], tmp_path, "sc", allow_missing=False)
    out = cutscene.splice(np.ones(SR) * 0.1, SR, [(0.1, 0.2)], tmp_path, "sc", allow_missing=True)
    np.testing.assert_array_equal(out, np.ones(SR) * 0.1)


def test_fit_line_matches_length_level_and_encoder_delay():
    orig = tone(120, 1.0, 0.2, sr=48000)
    y = tone(130, 1.1, 0.6, sr=SR)
    out = fit_line(y, SR, orig, 48000)
    assert len(out) == len(orig)
    assert np.all(out[-HCA_DELAY:] == 0)
    np.testing.assert_allclose(np.sqrt(np.mean(out[:-HCA_DELAY] ** 2)), np.sqrt(np.mean(orig**2)), rtol=0.02)
    assert np.abs(out).max() <= 0.98


def test_keep_original_restores_only_the_range():
    orig, new = np.full(SR, 0.1), np.full(SR, 0.5)
    out = cutscene.keep_original(new, orig, SR, [(0.4, 0.6)])
    pad = int(cutscene.PAD * SR)
    assert np.allclose(out[int(0.4 * SR) : int(0.6 * SR)], 0.1)  # inside: original
    assert np.allclose(out[: int(0.4 * SR) - pad], 0.5) and np.allclose(out[int(0.6 * SR) + pad :], 0.5)
