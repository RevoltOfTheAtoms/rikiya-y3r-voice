# Changelog

## [Unreleased]

### Added
- `rv dataset` rebuilds `dataset_v2` and `dataset_v3` from the manifests in `docs/dataset/` and checks every clip's
  SHA-256. The manifests record each clip's scene and sample range or sound bank and subsong, plus the by-ear keep
  and reject lists.
- docs/PIPELINE.md: versions, hashes and steps to reproduce the build on another machine.
- `docs/build/`: the segment spans, pitch targets and keep ranges the 1.1.0 build used.

## [1.1.0] - 2026-12-16

### Fixed
- **The original K3 voice played at the start of every talk-scene line.** The game plays the first ~1.4 s of each
  streamed talk line from the bank's cue file (`speech_*_rikiya.acb`) while the stream loads, then switches to the
  stream. 1.0.0 rebuilt only the streams, so each line began in the K3 actor's voice and jumped to the converted one,
  which sounded like two voices on top of each other. `talk-pack` now also writes the cue files (to `sound/`): the
  line starts come from the new streams, the stream hash matches the new file, and the 56 short lines that exist only
  in cue files are converted too. `talk-export` writes those lines as `<bank>_m<id>.wav`.
- Two cutscene lines (`r02_0500_doubtful_truck`, `r11_0500_mikio_is_dead`) stayed in the original voice: Rikiya is
  on the front L/R there, not the center channel. `cut-pack` now replaces his voice on L/R when separated stems exist
  in `WORK/lr/<scene>__<n>_{vocals,inst}.wav`; the rest of the mix stays the original.
- Other characters' voices inside Rikiya's cutscene windows were converted into his voice: Mikio's unsubtitled
  「うっす」 and 「はい」 in the first fight, and the edge of Kiryu's and others' lines next to his (19 ranges in 11
  scenes). `cut-pack --keep TSV` puts the original audio back in the listed ranges.
- `convert-groups` called Applio's `batch_infer`; current Applio names it `batch-infer`.
- SLLZ v2: chunks stored uncompressed (size top bit set) failed to decode.
- `tools/train_rvc2.sh` defaulted to `dataset_v3`; the approved model was trained on `dataset_v2`.

### Added
- `coverage`: decodes every Rikiya line the game can load (cutscene segments, stream files, `gv_files.cpk`, audio
  in cue files) with the installed mods applied, and lists the ones that still play the original voice. Exit
  status 1 if any do. It finds none in the 1.1.0 build.
- `talk-export` / `talk-pack` cover the minigame banks (`minig_*_rikiya`, 78 lines) and the gv voice sets
  (`gv_*_rikiya`, 88 lines; the battle-voice mod's `gv_fighter` and `gv_enemy` are left out). gv stream files come
  from `gv_files.cpk` and are written to `gv_files/`, which Shin Ryu Mod Manager binds over the archive.
- README: links to the two Nexus mods, a terms table, and the training data in "How it works".
- PIPELINE: training data and model section.
- CONTRIBUTING.md: the rules for everyone, the file layout and a release checklist. AGENTS.md points to it.
- Issue and pull request templates, CODEOWNERS.
- RESULTS: the 1.1.0 coverage numbers.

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
