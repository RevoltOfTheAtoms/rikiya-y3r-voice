# Changelog

## [Unreleased]

### Added
- README: where to get the finished mods, a terms table, and the training data in "How it works".
- PIPELINE: training data and model section.
- AGENTS.md, CLAUDE.md, CONTRIBUTING.md, issue and pull request templates, CODEOWNERS.

### Fixed
- `tools/train_rvc2.sh` defaulted to `dataset_v3`; the approved model was trained on `dataset_v2`.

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
