"""Pitch tracking with Applio's RMVPE model (loaded once, on first use)."""

import sys

import librosa
import numpy as np

from . import config

_model = None


def rmvpe():
    global _model
    if _model is None:
        sys.path.insert(0, str(config.APPLIO))
        from rvc.lib.predictors.RMVPE import RMVPE0Predictor

        _model = RMVPE0Predictor(str(config.RMVPE_WEIGHTS))
    return _model


def to_16k(y: np.ndarray, sr: int) -> np.ndarray:
    return librosa.resample(y.astype(np.float32), orig_sr=sr, target_sr=16000)


def f0(y: np.ndarray, sr: int) -> np.ndarray:
    """Pitch in Hz every 10 ms; 0 where unvoiced."""
    return rmvpe().infer_from_audio(to_16k(y, sr), thred=0.03)


def median_pitch(y: np.ndarray, sr: int, min_frames: int = 10) -> float | None:
    """Median pitch of the voiced frames, or None when fewer than min_frames are voiced."""
    v = f0(y, sr)
    v = v[v > 0]
    return float(np.median(v)) if len(v) >= min_frames else None


def semitones(hz_a: float, hz_b: float) -> float:
    """Interval from hz_b up to hz_a in semitones."""
    return float(12 * np.log2(hz_a / hz_b))
