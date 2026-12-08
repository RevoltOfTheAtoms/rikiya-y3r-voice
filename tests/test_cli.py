import importlib

import pytest

from rikiya_voice.__main__ import COMMANDS, main


@pytest.mark.parametrize("cmd", sorted(COMMANDS))
def test_every_command_resolves(cmd):
    mod, fn, _ = COMMANDS[cmd]
    assert callable(getattr(importlib.import_module(f"rikiya_voice.{mod}"), fn))


def test_unknown_command_exits_2(capsys):
    with pytest.raises(SystemExit) as e:
        main(["nope"])
    assert e.value.code == 2
    assert "commands:" in capsys.readouterr().out


def test_help_exits_0():
    with pytest.raises(SystemExit) as e:
        main(["--help"])
    assert e.value.code == 0


def test_fix_step_refuses_unpaired_lines(tmp_path, capsys):
    import numpy as np
    import soundfile as sf

    src, conv, out = tmp_path / "src", tmp_path / "conv", tmp_path / "out"
    src.mkdir()
    conv.mkdir()
    sf.write(conv / "line_output.wav", np.zeros(4000), 40000)
    with pytest.raises(SystemExit) as e:
        main(["crisp", str(src), str(conv), str(out)])
    assert "no source line" in str(e.value.code)
