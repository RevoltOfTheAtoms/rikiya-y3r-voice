import hashlib

import numpy as np
import soundfile as sf

from rikiya_voice.dataset import COLUMNS, build


def test_build_cuts_the_sample_range_and_checks_the_hash(tmp_path):
    iso, out = tmp_path / "iso", tmp_path / "out"
    iso.mkdir()
    y = np.random.default_rng(0).uniform(-0.5, 0.5, (44100, 2))
    sf.write(iso / "C01_0020_(Vocals)_model.wav", y, 44100)
    y, _ = sf.read(iso / "C01_0020_(Vocals)_model.wav")  # 16-bit, as the build reads it
    sf.write(tmp_path / "want.wav", y.mean(1)[100:900], 44100)
    good = hashlib.sha256((tmp_path / "want.wav").read_bytes()).hexdigest()
    rows = [
        COLUMNS,
        ["a.wav", "scene", "C01_0020", "", "100", "900", "44100", good],
        ["b.wav", "scene", "C01_0020", "", "100", "901", "44100", good],
    ]
    (tmp_path / "m.tsv").write_text("".join("\t".join(r) + "\n" for r in rows), encoding="utf8")
    assert build(tmp_path / "m.tsv", iso, tmp_path, out) == ["b.wav"]
    assert (out / "a.wav").read_bytes() == (tmp_path / "want.wav").read_bytes()
