import numpy as np
import pytest

SR = 40000


def tone(f: float, seconds: float, amp: float = 0.3, sr: int = SR) -> np.ndarray:
    t = np.arange(int(seconds * sr)) / sr
    return amp * np.sin(2 * np.pi * f * t)


@pytest.fixture
def rng():
    return np.random.default_rng(0)


@pytest.fixture
def speech_like(rng):
    """1.2 s: silence, a voiced 'word' with harmonics, a gap, a second word, silence."""

    def make(noise: float = 0.0):
        parts = [
            np.zeros(int(0.2 * SR)),
            sum(tone(150 * k, 0.3, 0.3 / k) for k in range(1, 6)),
            np.zeros(int(0.2 * SR)),
            sum(tone(180 * k, 0.3, 0.3 / k) for k in range(1, 6)),
            np.zeros(int(0.2 * SR)),
        ]
        y = np.concatenate(parts)
        return y + noise * rng.standard_normal(len(y))

    return make
