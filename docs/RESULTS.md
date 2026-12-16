# Results

Measured on all 181 cutscene lines and 285 talk lines, before the fix chain and per-line pitch work, and on the final
build (v4, installed as mod v3 on 2026-12-07). The commands are in `rikiya_voice/checks.py`.

| Measure | Cutscenes before → after | Talk before → after | What it means |
|---|---|---|---|
| Added hiss (`hiss`) | 5.1 % → **1.4 %** | 16.4 % → **3.8 %** | share of speech frames where the conversion is > 6 dB brighter above 4 kHz than the actor |
| Word starts vs actor (`natural`, attack) | −3.6 → **−2.6 dB** | −9.7 → **−5.5 dB** | how much softer word starts are than the actor's (0 = as sharp) |
| Voice match (`vmatch`) | 0.809 → **0.821** | 0.854 → **0.865** | cosine to the Y3R Rikiya centroid; real Y3R lines score about 0.82–0.84 |
| Shout fixed ring (`shout`) | 8.0 → **6.8 dB** | | metallic tone that stays put while the pitch moves |
| Pitch error on matched lines | 3.9 → **0.3 st** | | median pitch vs OG Rikiya's same line in Y3R |

Listening decisions came first; the numbers were used to confirm what was heard and to catch regressions:

- A pitch flatten (0.55) sounded "sluggish" and was removed.
- The talk lines at a flat +5 shift sounded "scuffed"; the fitted talk rule fixed it.
- A breath blend and a consonant lift were tested and rejected: the first made vowels sizzle, the second gained
  0.4 dB.
- The `onset` step capped samples one by one and flattened peaks (117 flat-topped runs across the talk lines).
  Turning the whole line down instead brought it to 21.

The refactor into this package reproduces the v4 build bit for bit: every fix step matches on all 466 lines
(`tests/test_regression_local.py`), and `cut-pack` and `talk-pack` reproduce the installed stream and cue files byte
for byte.

## 1.1.0

`coverage` decodes every Rikiya line the game can load with the mod installed: 131 files, 972 lines (cutscene
segments, talk streams and their prefetches, short lines held in cue files, minigames, gv voice sets). None plays the
original voice. 1.0.0 failed this check on every talk line, which started in the K3 actor's voice.

Inside Rikiya's cutscene windows, 19 ranges in 11 scenes held another character's voice and now keep the original
audio. 5 more places, where two characters talk at the same moment, stay converted.
