# Pipeline

Commands run from the working folder as `python -m rikiya_voice <command>` (shown below as `rv <command>`).
Applio steps run in Applio's own Python; packing needs `cricodecs` (the `pack` extra).

## 0. Training data and model

The voice model learns from Yakuza 3 Remastered only. The approved model (`rikiya_y3v2`) was trained on
`dataset_v2`: 164 mono clips, 5 min 36 s, kept at their source rate (44.1 or 48 kHz).

| Clips | Source | How they were picked |
|---|---|---|
| 122 | cutscene center channels | cut into speech chunks, vocal-separated, scored against verified Rikiya lines with a speaker-embedding model (Resemblyzer), then kept or rejected by ear |
| 7 | cutscene center channels | cut by hand from the first chapters (C01-C03); the first verified set |
| 35 | sound banks | battle, reaction, minigame and one-shot clips |

```bash
rv centers y3_centers "<Y3_DIR>/data/auth/*/*.adx"   # the same center channels step 2 uses
DATASET=dataset_v2 MODEL=rikiya_y3v2 tools/train_rvc2.sh
```

`tools/train_rvc2.sh` runs Applio's preprocess, feature extraction and training: 40 kHz, RMVPE pitch, contentvec
features, 300 epochs, batch 8, pretrained base.

Picking the clips was partly by ear, so the result is recorded in `docs/dataset/` instead of a picking command:

| File | What |
|---|---|
| `dataset_v2.tsv`, `dataset_v3.tsv` | every clip: scene and sample range in `y3_iso`, or sound bank and subsong; rate; SHA-256 |
| `y3_iso.tsv` | SHA-256 of each scene's center channel (`y3_centers`) and its separated vocals (`y3_iso`) |
| `candidates.tsv` | the 950 scored candidate chunks (number, scene, start, end in seconds, scores) |
| `keep_by_ear.txt`, `reject_by_ear.txt` | candidate numbers kept or rejected by listening |

```bash
# the 20 scenes in y3_iso.tsv: center channels, then vocals (audio-separator's default BS-Roformer model, 44.1 kHz)
audio-separator y3_iso_in/*.wav --output_dir y3_iso --single_stem Vocals --output_format WAV --model_file_dir sep_models
rv dataset docs/dataset/dataset_v2.tsv dataset_v2    # sound banks are read from y3r_source/snda2 (--banks)
rv dataset docs/dataset/dataset_v3.tsv dataset_v3
```

`y3_iso_in` holds copies of those scenes' `y3_centers` files. `rv dataset` checks every clip against its SHA-256 and
lists the ones that differ; if they do, compare `y3_iso` with `y3_iso.tsv` to see whether the separation step
changed.

`dataset_v3` is a second set (137 clips, 4 min 51 s, most short game-bank clips removed). It is not used for
training: it is the reference for what Rikiya sounds like in `og-levels` and the voice-match check
(`RIKIYA_REF_DIR`).

## 1. Cutscene lines

```bash
rv subs j subs_j.tsv                                 # K3 subtitle tables: scene, start, end (frames), speaker, text
rv segments subs_j.tsv k3_segments_v3.tsv dub/cut3   # align to the audio, Rikiya spans; writes dub/cut3/subs_aligned.tsv
rv cut-export k3_segments_v3.tsv dub/cut3            # dub/cut3/seg/<scene>__NNN.wav (center channel)
```

Subtitle time and audio time can differ (r00_0601 is 167 s off; r11_0800 drifts 4-8 s). `segments` finds one offset
per scene, then a per-line offset, and widens each span to the edges of its speech without entering another
speaker's line.

## 2. OG pitch for each cutscene line

```bash
rv centers y3_centers "<Y3_DIR>/data/auth/*/*.adx"   # Y3R center channels
rv transcribe y3_centers_tx.tsv y3_centers/*.wav     # Japanese transcript with timestamps
# separate the Y3R vocals into y3_iso/<scene>.wav (any vocal-separation model; audio-separator was used)
rv match pairs.tsv others.tsv                        # K3 line -> same Y3R line, by text and scene order
rv og-levels pairs.tsv others.tsv y3_iso og_levels.tsv
rv og-guard og_levels.tsv <plus4_dir> dub/cut3/seg og_map.tsv pairs.tsv
```

`og-levels` keeps only 1.5 s slices that sound like Rikiya (speaker embedding closer to him than to any other
speaker of the scene). `og-guard` drops a target when it is > 12 st from a plain +4 conversion, when the pair is out
of scene order, or when the Y3R window is longer than 2 × the K3 line + 2 s. `<plus4_dir>` holds the lines converted
at a plain +4 shift (`convert-groups` with a single `p4` folder).

## 3. Conversion

```bash
rv convert-target og_map.tsv conv/cut_og             # matched lines: exact OG pitch (2 passes)
rv talk-export k3_speech                             # talk lines from the game banks
rv talk-groups k3_speech groups/talk                 # unmatched lines: talk rule -> p<shift> folders
rv convert-groups groups/talk conv/talk
```

Approved settings (defaults): RVC2 model, index rate 0.4, protect 0.35, FCPE pitch extraction.
The talk rule `OG = 0.79 × actor + 4.1 st` (semitones above 100 Hz, cap 300 Hz) was fitted on the 79 cutscene lines
that have an OG target. Real Rikiya rises less than the K3 actor when he raises his voice.

## 4. Fix chain

Each step is gain-only, keeps length and sample rate, and uses the K3 actor's line as a guide (same timing).

```bash
rv dehiss  conv/x out/1                      # -15 dB above 4 kHz in quiet frames
rv crisp   <src> out/1 out/2                 # pull filled consonant gaps down to the actor's level
rv hfguide <src> out/2 out/3                 # highs at most 6 dB brighter than the actor
rv onset   <src> out/3 out/4                 # word starts follow the actor's rise (+10 dB max, +3 on shouts)
rv whisper <src> out/4 out/5                 # unvoiced frames no louder than the actor
```

`<src>` is `dub/cut3/seg` for cutscenes and `k3_speech` for talk lines.

A few cutscene lines are on the front L/R, not the center channel (`coverage` lists them as original). Separate the
segment window's L/R with audio-separator at the scene's rate (`--sample_rate 48000`) into
`dub/cut3/lr/<scene>__<n>_vocals.wav` and `_inst.wav`, convert the vocals' mid as a talk line, and `cut-pack` puts
it back on L/R.

A segment window is a subtitle span, so it can hold another character's voice: a short reply with no subtitle
(Mikio's 「うっす」 and 「はい」 in the first fight) or the start or end of the next speaker's line. `k3_keep.tsv` lists
those ranges (scene, start, end) and `cut-pack --keep` puts the original audio back there. Only ranges with a quiet
gap between the two voices can be kept; where they talk over each other, the window stays converted.

## 5. Pack and check

```bash
rv cut-pack k3_segments_v3.tsv dub/cut3 out/5 mod/stream --keep k3_keep.tsv
rv talk-pack out/5_talk mod/stream                  # stream files; cue files to mod/sound, gv files to mod/gv_files
rv cut-mix k3_segments_v3.tsv dub/cut3 out/5 r06_0600_enter_hotel hotel.wav   # listening copy
rv hiss <src> v4=out/5 ; rv natural <src> v4=out/5 ; rv shout v4=out/5 ; rv vmatch v4=out/5
rv coverage                                          # Rikiya lines the installed mods leave in the original voice
```

HCA streams are re-encoded as v2.0 at the original block size: a 1.5× bitrate stream froze a cutscene in game, and
cricodecs 1.2.0's v3.0 encoder outputs broken audio. The encoder adds 128 samples of delay; the input is pre-shifted
so the result is sample-exact.

## Reproduce on another machine

Training is not bit-exact: Applio seeds with 1234, but GPU kernels and data loading vary between runs. A retrained
model sounds close to the approved one, not identical, so keep a private copy of the trained model. Never commit it.
The two datasets can be rebuilt from the game with `rv dataset` (step 0); a private copy saves the separation step.

Versions the approved 1.1.0 build was made with:

| Part | Version |
|---|---|
| GPU | NVIDIA RTX 5060 Ti, CUDA 12.8 |
| Applio | commit `264342672625f4fe4249e2f4d1c5c3a613a932a5` (4 Dec 2026), plus `patches/applio-rikiya-f0.patch` |
| Applio's Python | 3.12.16 (environments made with uv 0.13.13): torch and torchaudio 2.11.0+cu128, numpy 2.4.6, librosa 0.11.0, faiss-cpu 1.14.3, soundfile 0.14.0 |
| Separation and packing Python | 3.12.16: audio-separator 0.49.1, onnxruntime-gpu 1.32.0, cricodecs 1.2.0 |
| Vocal separation model | `model_bs_roformer_ep_317_sdr_12.9755.ckpt` (downloaded by audio-separator) |
| Transcription model | `openai/whisper-small` (downloaded from Hugging Face on first use) |
| Pretrained base | Applio's `hifi-gan/f0G40k.pth` and `f0D40k.pth` |

Training settings are in `tools/train_rvc2.sh` (40 kHz, RMVPE, contentvec, 300 epochs, batch 8, 8 CPU cores). The
resulting `config.json` has seed 1234, learning rate 0.0001, segment size 12800.

SHA-256 of the files, to check a copy or a download:

| File | SHA-256 |
|---|---|
| `rikiya_y3v2_300e_8400s.pth` | `b852c23f68c23eb09852d0690e276defae4add2090a9aa31b6c05c0302e94b5b` |
| `rikiya_y3v2.index` | `6e6e5ba09871f2f69caedaff0ccfd3ca33a174297c1998cb1b1085d68f2da245` |
| `f0G40k.pth` | `3b2c44035e782c4b14ddc0bede9e2f4a724d025cd073f736d4f43708453adfcb` |
| `f0D40k.pth` | `6b6ab091e70801b28e3f41f335f2fc5f3f35c75b39ae2628d419644ec2b0fa09` |

The tables the 1.1.0 build was made from are in `docs/build/`. Use them instead of regenerating, so the build
matches 1.1.0:

| File | What | Made by |
|---|---|---|
| `k3_segments_v3.tsv` | Rikiya's 181 cutscene line spans: scene, start, end (s) | `rv segments` (step 1) |
| `og_map.tsv` | the target pitch (Hz) for the 79 cutscene lines matched to a Y3R line | `rv og-guard` (step 2) |
| `k3_keep.tsv` | 19 ranges inside Rikiya's segments that keep the original audio: scene, start, end (s) | by hand, from the checks and listening (step 5) |

`og_map.tsv` names each line by its `dub/cut3/seg/` path, which `rv cut-export` recreates.

On a new machine:

1. Clone this repo and Applio at the commit above, apply the patch, and install both Pythons with the versions above.
2. Restore the private backup: the model and index into `applio/logs/rikiya_y3v2/`. Check the hashes. Rebuild the
   datasets with `rv dataset` (step 0), or restore them from the backup.
3. Copy the three tables from `docs/build/` into the working folder, then run steps 1 to 5 (skip `rv segments`
   and step 2's matching, which made them). With the backed-up model the build matches 1.1.0. Without it, retrain with
   `tools/train_rvc2.sh` and compare with `rv vmatch` before replacing anything.
