# rikiya-y3r-voice

![rikiya-y3r-voice](docs/banner.png)

Pipeline that re-voices Rikiya Shimabukuro in **Yakuza Kiwami 3** with his voice from **Yakuza 3 Remastered**.
An RVC model converts the K3 actor's lines; the K3 timing, lip sync, music and other voices stay untouched.
The output is a set of drop-in `.awb` files for an SRMM mod.

This repository holds code only. It contains no game audio, no trained model and no dataset: you need your own
copies of both games, and you train the model yourself (`tools/train_rvc2.sh`).

## How it works

```mermaid
flowchart LR
    subgraph K3[Yakuza Kiwami 3]
        S[subtitles<br/>speaker ids] --> G[segments<br/>align + cut]
        T[talk banks] --> TE[talk-export]
    end
    subgraph Y3R[Yakuza 3 Remastered]
        C[centers] --> TR[transcribe]
    end
    G --> M[match<br/>same line in Y3R]
    TR --> M
    M --> OG[og-levels + og-guard<br/>OG pitch per line]
    OG --> CV[RVC conversion<br/>exact OG pitch]
    G --> CV
    TE --> TG[talk pitch rule] --> CV
    CV --> F[fix chain<br/>dehiss, crisp, hfguide,<br/>onset, whisper]
    F --> P[cut-pack / talk-pack<br/>HCA v2.0, original block size]
```

1. **Find his lines.** K3's own subtitle tables say who speaks when (speaker 148 = Rikiya). Subtitles are aligned to
   the audio, then each Rikiya span is cut from the scene's center channel.
2. **Find the same line in Y3R.** Subtitle text is matched against a Japanese transcript of the Y3R scenes.
3. **Pitch.** Matched lines are converted to OG Rikiya's exact median pitch for that line. Lines with no match use a
   rule fitted on the matched ones: `OG = 0.79 × actor + 4.1 st`, capped at 300 Hz.
4. **Fix chain.** Five gain-only steps guided by the K3 actor's line (same timing) remove what RVC adds: hiss in gaps,
   filled consonant gaps, high-frequency "tsss", smeared word starts, and smeared whispers.
5. **Pack.** Only the center channel changes, only inside his segments. Streams are re-encoded as HCA v2.0 at the
   original block size; lengths are sample-exact.

Details: [docs/PIPELINE.md](docs/PIPELINE.md). Measured results: [docs/RESULTS.md](docs/RESULTS.md).
Code audit: [docs/AUDIT.md](docs/AUDIT.md).

## Setup

Requirements:

- [Applio](https://github.com/IAHispano/Applio) (RVC, RMVPE) with [patches/applio-rikiya-f0.patch](patches/applio-rikiya-f0.patch)
  applied: `git -C applio apply ../patches/applio-rikiya-f0.patch`. It adds `RIKIYA_F0_TARGET` (exact median pitch).
- [vgmstream](https://github.com/vgmstream/vgmstream) CLI.
- Python 3.10+: `pip install -e ".[pack,voice,plot]"` (`asr` extra for transcription).

Paths are read from environment variables, defaulting to folders under the working folder:

| Variable | Default | What |
|---|---|---|
| `RIKIYA_WORK` | `.` | working folder |
| `APPLIO_DIR` | `applio` | Applio checkout |
| `VGMSTREAM` | `tools_vgmstream/vgmstream-cli(.exe)` | vgmstream CLI |
| `K3_DIR` | Steam `YakuzaKiwami3` | Yakuza Kiwami 3 install |
| `Y3_DIR` | Steam `Yakuza 3` | Yakuza 3 Remastered install |
| `RVC_MODEL`, `RVC_INDEX_FILE` | `applio/logs/rikiya_y3v2/...` | trained model |
| `RIKIYA_REF_DIR` | `dataset_v3` | clean Y3R Rikiya lines (voice reference) |

## Usage

```bash
python -m rikiya_voice            # list commands
python -m rikiya_voice onset -h   # arguments of one command
```

The fix steps all read `SRC_DIR CONV_DIR OUT_DIR`: the K3 actor's lines (`<line>.wav`), the converted lines
(`<line>_output.wav`) and an output folder. A converted line without its source line is an error.

## Development

```bash
pip install -e ".[dev]"
ruff check . && ruff format --check .
pytest
```

`tests/test_regression_local.py` reruns every fix step on the approved build's own inputs and requires
bit-identical output. It needs the local working data and is skipped elsewhere.

## License

MIT, see [LICENSE](LICENSE). Yakuza, Rikiya and all game audio belong to SEGA; nothing from the games is included.
