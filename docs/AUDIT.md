# Code audit (2026-12-08)

The audit covered the 25 one-file scripts that built mod v3, before they were refactored into this package.
Each finding below says what was wrong, what could happen, and its status in this repository.

## Bugs

| # | Finding | Effect | Status |
|---|---|---|---|
| 1 | `y3_centers`, `k3_centers` ran vgmstream without checking its exit code and reused one `_tmp.wav` | a failed decode silently saved the previous scene's audio under the new name | **Fixed**: `formats.decode` raises on failure; one temp file per output |
| 2 | `repack_talk` and every fix step skipped missing files silently | a missing converted line shipped the original K3 actor line in the mod | **Fixed**: missing files are an error; `--allow-missing` skips with a warning |
| 3 | `build_cut pack` scaled the whole 6-channel scene when its peak passed 0.999 | music, effects and other voices turned down with Rikiya's line | **Fixed**: only the converted segment is scaled (`cutscene.splice`) |
| 4 | `build_cut` crossfade assumed segments of at least 60 ms | shorter segments made a wrong fade or an error | **Fixed**: fade length capped at half the segment |
| 5 | `per_line_pitch` crashed when a converted line had no voiced frames (`None` into `log2`) | the whole batch stopped | **Fixed**: the line is reported for a manual check, the batch continues |
| 6 | `build_cut` read channel 2 without checking the channel count | stereo input crashed with an index error | **Fixed**: checked with a clear message |
| 7 | `added_hiss` and `shout_check` divided by zero or indexed empty results on empty sets | crash instead of a report | **Fixed**: "no lines" row |

## Correctness risks

| # | Finding | Status |
|---|---|---|
| 8 | Defaults differed from the approved chain (dehiss shelf 3 dB vs 0, whisper margin 3 dB vs 0, index 0.6 / protect 0.4 / RMVPE vs 0.4 / 0.35 / FCPE); a run without the right env vars gave a different sound | **Fixed**: defaults are the approved values (`config.RVC_SETTINGS`, step options) |
| 9 | `assert` used for input validation (HCA header, subtitle table layout); `python -O` removes asserts | **Fixed**: explicit `ValueError` |
| 10 | `crisp` did not mix stereo input to mono | **Fixed**: shared `load_mono` |
| 11 | `onset` and `whisper` place 5 ms frames half a frame late (2.5 ms) when turning frame gains into sample gains | **Kept**, documented in code: the approved sound used it; inaudible at 5 ms smoothing. Change only with a listening check |
| 12 | `convert-groups` could inherit a stray `RIKIYA_F0_TARGET` from the shell | **Fixed**: set to 0 explicitly |

## Maintainability

| # | Finding | Status |
|---|---|---|
| 13 | Hard-coded paths: Steam folders, a personal tools folder, a temp scratch path, fixed input file names | **Fixed**: `config.py`, every path overridable by env var; inputs are arguments |
| 14 | RMVPE loader copied about 10 times with mixed relative paths; load-mono, envelope and level-offset code duplicated | **Fixed**: `pitch.py`, `audio.py`, `batch.py` |
| 15 | `per_line_pitch` changed the process's working directory and left its log file open | **Fixed** |
| 16 | Windows-only interpreter path for Applio | **Fixed**: `config.APPLIO_PYTHON` picks `Scripts/` or `bin/` |
| 17 | Magic constants (talk rule 0.79 / 4.1, thresholds) without names or provenance | **Fixed**: named constants with their source in comments |
| 18 | No tests, no lint | **Fixed**: 54 unit tests on synthetic audio, a bit-exact regression test against the approved build, ruff, CI |
| 19 | An external PARC reader imported from a personal folder | **Fixed**: minimal reader in `formats.py`, with tests |

## Security

No secrets, credentials or network calls in the code. Subprocesses (vgmstream, Applio) get argument lists, never a
shell string. The repository ignores everything except its own code folders, so game audio, models and datasets
can't be committed by accident (`.gitignore` is a whitelist). CI runs with a read-only token and SHA-pinned actions.
