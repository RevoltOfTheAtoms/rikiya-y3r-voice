"""Japanese transcription with timestamps (openai/whisper-small via transformers, CUDA).

Output TSV: file, start s, end s, text.
"""

import argparse


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out_tsv")
    p.add_argument("wavs", nargs="+")
    a = p.parse_args(argv)
    import librosa
    import torch
    from transformers import pipeline

    asr = pipeline("automatic-speech-recognition", model="openai/whisper-small", device=0, torch_dtype=torch.float16)
    with open(a.out_tsv, "w", encoding="utf8") as o:
        for f in a.wavs:
            y, _ = librosa.load(f, sr=16000)
            r = asr(
                y,
                return_timestamps=True,
                chunk_length_s=30,
                generate_kwargs={"language": "japanese", "task": "transcribe"},
            )
            for ch in r["chunks"]:
                o.write(f"{f}\t{ch['timestamp'][0]}\t{ch['timestamp'][1]}\t{ch['text']}\n")
            print(f, "|", r["text"][:80], flush=True)
