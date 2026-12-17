# Contributing

Bug reports and pull requests are welcome. These rules apply to everyone, people and coding agents alike.

## Before you open a pull request

1. Install the dev tools: `pip install -e ".[dev]"`.
2. Run `ruff check .`, `ruff format --check .` and `pytest`. CI runs the same checks on Python 3.10 and 3.12.
3. Add a line to `CHANGELOG.md` under `[Unreleased]`.

## Rules

- **No game data in the repo.** No audio (`.wav`, `.awb`, `.acb`, `.hca`, `.adx`), models (`.pth`, `.index`),
  datasets, anything extracted from the games, or personal paths. `.gitignore` is a whitelist: a new top-level file
  or folder needs a `!/name` line there to be tracked.
- **Keep audio at its source sample rate.** No downsampling and no 22 kHz models.
- **Fix steps are gain-only.** They change level per frame or band and keep length and sample rate. Each one is
  `apply(y, sr, guide, ...)` in its own module.
- **Defaults are the approved build.** `config.py` defaults and fix-step parameters only change on purpose. A change to
  either changes the sound: say what you heard and measured (`python -m rikiya_voice hiss|natural|shout|vmatch`) in
  the pull request. `tests/test_regression_local.py` must still pass bit for bit; it runs only where the local
  working data exists.
- **Paths come from environment variables** through `config.py`. No hard-coded absolute paths.
- **The battle-voice mod is a separate project.** It uses real Y3R clips and is not built here.
- **Japanese voice only.** The English and Chinese dub files are not changed.
- The version in `pyproject.toml` changes only at a release.
- Commit messages and docs say what a change does, not how good it is.

## Where things are

| Path | What |
|---|---|
| `rikiya_voice/__main__.py` | the CLI: every command is a line in `COMMANDS` |
| `rikiya_voice/config.py` | all paths (environment variables) and the approved defaults |
| `rikiya_voice/{dehiss,crisp,hfguide,onset,whisper}.py` | the five fix steps |
| `rikiya_voice/cutscene.py` | cutscene segments: export, splice, L/R lines, keep ranges, packing |
| `rikiya_voice/talk.py` | talk, minigame and gv banks: export and packing of stream and cue files |
| `rikiya_voice/formats.py` | game formats: PARC, SLLZ, HCA helpers |
| `rikiya_voice/checks.py` | measurements and `coverage` |
| `tests/` | unit tests; `test_regression_local.py` is the bit-exact check against the approved build |
| `rikiya_voice/dataset.py`, `docs/dataset/` | the training and reference sets: manifests and `rv dataset` |
| `docs/build/` | the segment, pitch-target and keep tables the 1.1.0 build used |
| `tools/train_rvc2.sh` | Applio training of the model |
| `patches/applio-rikiya-f0.patch` | adds `RIKIYA_F0_TARGET` (exact median pitch) to Applio |

How the pipeline runs end to end: [docs/PIPELINE.md](docs/PIPELINE.md).

## Releasing

1. Rebuild the mod files with `cut-pack` and `talk-pack` (docs/PIPELINE.md, step 5) and install them.
2. Run `python -m rikiya_voice coverage`. It must report 0 lines still in the original voice.
3. Play the changed scenes in game.
4. Set the version in `pyproject.toml` and the mod's `mod-meta.yaml`, and turn `[Unreleased]` in `CHANGELOG.md` into
   the version and date.
5. Merge to `main` through a pull request, then tag `vX.Y.Z` and publish the GitHub release.
6. Upload the zip of the mod folder to Nexus Mods.

Security issues: see [SECURITY.md](SECURITY.md).
