# AGENTS.md

Instructions for coding agents working in this repository. Humans: see [README.md](README.md) and
[CONTRIBUTING.md](CONTRIBUTING.md).

## What this is

A Python package (`rikiya_voice`) that re-voices Rikiya in Yakuza Kiwami 3 (K3) with his Yakuza 3 Remastered (Y3R)
voice using an RVC2 model. One CLI: `python -m rikiya_voice <command>`; commands are registered in the `COMMANDS`
dict in `rikiya_voice/__main__.py`. Pipeline: [docs/PIPELINE.md](docs/PIPELINE.md).

## Layout

| Path | What |
|---|---|
| `rikiya_voice/config.py` | all paths (env vars) and the approved defaults (`RVC_SETTINGS`, pitch rules) |
| `rikiya_voice/{dehiss,crisp,hfguide,onset,whisper}.py` | the five fix steps |
| `rikiya_voice/{cutscene,talk}.py` | export and AWB packing |
| `tests/` | unit tests; `test_regression_local.py` is the bit-exact check against the approved build |
| `tools/train_rvc2.sh` | Applio training of the model |
| `patches/applio-rikiya-f0.patch` | adds `RIKIYA_F0_TARGET` to Applio |

## Commands

```bash
pip install -e ".[dev]"
ruff check . && ruff format --check .
pytest
```

CI runs ruff and pytest on Python 3.10 and 3.12. Both must pass.

## Rules

- **No game data in the repo.** No audio (`.wav`, `.awb`, `.hca`, `.adx`), models (`.pth`, `.index`), datasets or
  personal paths. `.gitignore` is a whitelist: a new top-level file or folder must get a `!/name` line to be tracked.
- **No downsampling.** Keep every file at its source sample rate; never use a 22 kHz model or resample to a lower rate.
- **Fix steps are gain-only.** They change level per frame or band and keep length and sample rate. Signature:
  `apply(y, sr, guide, ...)`.
- **Defaults are the approved build.** Do not change `config.py` defaults or fix-step parameters unless asked. If a
  change touches a fix step, `tests/test_regression_local.py` must still pass bit-for-bit (it runs only where the
  local working data exists).
- **Paths come from environment variables** via `config.py`. No hard-coded absolute paths.
- **The battle-voice mod is separate.** It uses real Y3R clips and is not built here; do not merge it into this
  pipeline.
- Do not bump the version in `pyproject.toml` unless asked. Add changes to `CHANGELOG.md` under `[Unreleased]`.
- Commit messages and docs state what a change does, not how good it is.
