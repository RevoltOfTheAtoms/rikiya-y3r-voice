"""Audio helpers shared by the pipeline steps."""

from pathlib import Path

import librosa
import numpy as np
import soundfile as sf


def load_mono(path: str | Path) -> tuple[np.ndarray, int]:
    """Read a file as float64, mixing channels to mono."""
    y, sr = sf.read(path)
    return (y.mean(1) if y.ndim > 1 else y), sr


def fit_length(x: np.ndarray, n: int) -> np.ndarray:
    """Zero-pad or trim to exactly n samples."""
    return np.pad(x, (0, max(0, n - len(x))))[:n]


def load_guide(path: str | Path, sr: int, n: int) -> np.ndarray:
    """The K3 actor's line, resampled to sr and fitted to n samples. Used only to analyse, never mixed in."""
    return fit_length(librosa.load(path, sr=sr)[0], n)


def resample(y: np.ndarray, sr: int, target: int) -> np.ndarray:
    """High-quality resample (soxr_vhq); returns y unchanged when the rates already match."""
    return y if sr == target else librosa.resample(y, orig_sr=sr, target_sr=target, res_type="soxr_vhq")


def rms(x: np.ndarray) -> float:
    return float(np.sqrt((x**2).mean()) + 1e-9)


def rms_db(x: np.ndarray, hop: int, frame: int | None = None) -> np.ndarray:
    """Frame loudness in dB; frame i is centred on sample i * hop."""
    return 20 * np.log10(librosa.feature.rms(y=x, frame_length=frame or 2 * hop, hop_length=hop)[0] + 1e-7)


def level_offset(conv_db: np.ndarray, guide_db: np.ndarray, below_peak: float = 20) -> float:
    """dB offset between two time-aligned lines, measured on the guide's loud frames."""
    loud = guide_db > guide_db.max() - below_peak
    return float(np.median(conv_db[loud]) - np.median(guide_db[loud]))


def frames_to_samples(values: np.ndarray, hop: int, n: int, offset: float = 0.0) -> np.ndarray:
    """Linearly interpolate per-frame values (frame i at sample i * hop + offset) to n samples."""
    return np.interp(np.arange(n), np.arange(len(values)) * hop + offset, values)


def write_wav(path: str | Path, y: np.ndarray, sr: int) -> None:
    """Write 16-bit PCM WAV (the format the game's encoder input and the earlier sets use)."""
    sf.write(path, y, sr, subtype="PCM_16")
