# Changelog

## [Unreleased]

### Added
- README: links to the two Nexus mods, a terms table, and the training data in "How it works".
- PIPELINE: training data and model section.
- AGENTS.md, CLAUDE.md, CONTRIBUTING.md, issue and pull request templates, CODEOWNERS.
- `coverage`: lists every Rikiya line the game can load (cutscene segments, stream files, gv_files.cpk, audio in cue
  files) that still plays the original voice, with the installed mods applied.

### Fixed
- `tools/train_rvc2.sh` defaulted to `dataset_v3`; the approved model was trained on `dataset_v2`.
- Talk lines started in the original actor's voice: the first ~1.4 s of each line plays from the bank's cue file
  (`speech_*_rikiya.acb`), which was not rebuilt. `talk-pack` now also writes the cue files (to `sound/`): line starts
  taken from the new stream, the 56 lines held only in cue files converted, the stream hash updated. `talk-export`
  exports those lines as `<bank>_m<id>.wav`.
- `convert-groups` called Applio's `batch_infer`; current Applio names it `batch-infer`.
- SLLZ v2: chunks stored uncompressed (size top bit set) failed to decode.

## [1.0.0] - 2026-12-08

### Added
- `rikiya_voice` package with one CLI (`python -m rikiya_voice`) for the whole pipeline: subtitles, segments,
  matching, OG pitch, conversion, five fix steps, packing and checks.
- `talk-export`: decodes the talk lines from the game banks.
- Unit tests, a bit-exact regression test against the approved v4 build, ruff, GitHub Actions CI.
- Docs: pipeline, results, code audit.

### Changed
- Defaults are the approved chain's settings.
- All paths come from `config.py` / environment variables.

### Fixed
- Audit findings 1-19 in `docs/AUDIT.md` (silent skips, unchecked vgmstream failures, whole-scene gain, crash cases).
