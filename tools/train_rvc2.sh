#!/usr/bin/env bash
# Train the RVC2 Rikiya model with Applio (40 kHz, RMVPE features, 300 epochs). Run from the working folder.
#   DATASET  folder of Y3R Rikiya clips (default: dataset_v2, the set the approved model was trained on)
#   MODEL    model name under applio/logs (default: rikiya_y3v2)
set -euo pipefail
DATASET="$(cd "${DATASET:-dataset_v2}" && pwd)"
MODEL="${MODEL:-rikiya_y3v2}"
cd "${APPLIO_DIR:-applio}"
if [ -x env/Scripts/python.exe ]; then PY=env/Scripts/python.exe; else PY=env/bin/python; fi
"$PY" core.py preprocess --model-name "$MODEL" --dataset-path "$DATASET" --sample-rate 40000 --cpu-cores 8 \
  --cut-preprocess Automatic --normalization-mode post
"$PY" core.py extract --model-name "$MODEL" --f0-method rmvpe --gpu 0 --sample-rate 40000 --embedder-model contentvec \
  --cpu-cores 8 --include-mutes 2
"$PY" core.py train --model-name "$MODEL" --total-epoch 300 --save-every-epoch 50 --save-only-latest \
  --save-every-weights --sample-rate 40000 --batch-size 8 --gpu 0 --pretrained --index-algorithm Auto
ls -la "logs/$MODEL"
