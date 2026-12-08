"""Pitch rule, pairing guard and text matching."""

import pytest

from rikiya_voice.convert import talk_shift
from rikiya_voice.og_guard import longest_ordered
from rikiya_voice.pairs import norm, sim


@pytest.mark.parametrize(
    ("actor_hz", "shift"),
    [
        (110, 4),  # normal talking voice: about +4 st
        (230, 1),  # raised voice: real Rikiya rises less than the K3 actor
        (400, -2),  # very high line: capped at 300 Hz, shift clipped to -2
        (None, 4),  # unvoiced line: treated as 111 Hz
    ],
)
def test_talk_shift_rule(actor_hz, shift):
    assert talk_shift(actor_hz) == shift


def test_talk_shift_never_targets_above_cap():
    for hz in range(80, 400, 5):
        assert hz * 2 ** (talk_shift(hz) / 12) <= 300 * 2 ** (0.5 / 12) or talk_shift(hz) == -2


def test_longest_ordered_drops_out_of_order_repeat():
    # line 001 (a short repeated line) matched a later copy at 50 s; the scene's order says it belongs before 20 s
    starts = [("000", 10.0), ("001", 50.0), ("002", 20.0), ("003", 30.0)]
    assert longest_ordered(starts) == {"000", "002", "003"}


def test_longest_ordered_keeps_ordered_scene():
    starts = [("000", 1.0), ("001", 2.0), ("002", 2.0), ("003", 9.0)]
    assert longest_ordered(starts) == {"000", "001", "002", "003"}


def test_longest_ordered_empty():
    assert longest_ordered([]) == set()


def test_norm_ignores_punctuation_and_long_vowels():
    assert norm("兄貴！ …そうだ、ー") == norm("兄貴そうだ")


def test_sim_identical_and_different():
    assert sim("兄貴", "兄貴") == 1.0
    assert sim("兄貴", "ハブ") == 0.0
