"""Finding whistles in a match's sound (docs/spec/detection.md). Numbers in, numbers out: no files, no downloading."""
from typing import NamedTuple

import numpy as np

SR = 12000  # samples a second: enough for a whistle's 3 to 4.5 kHz
N = 640  # samples a frame: 53 ms, 18.75 Hz a bin
HOP = 160  # a new frame every 13 ms
STEP = HOP / SR
_BIN = SR / N
_LOW, _HIGH, _FLOOR = round(2000 / _BIN), round(5000 / _BIN), round(300 / _BIN)
_WINDOW = np.hanning(N).astype(np.float32)


class Frames(NamedTuple):
    freq: np.ndarray  # the strongest pitch between 2 and 5 kHz
    tone: np.ndarray  # how much of that band's sound is at that one pitch: near 1 for a whistle, near 0 for noise
    band: np.ndarray  # how much of all the sound is in that band
    level: np.ndarray  # loudness, dB


class Whistle(NamedTuple):
    start: float
    end: float
    freq: float
    level: float  # how loud the whistle itself is, dB: not the gym around it


def frames(samples):
    """One row for each 13 ms of mono sound at SR. Frame i starts at sample i * HOP."""
    if len(samples) < N:
        return Frames(*(np.zeros(0) for _ in range(4)))
    windows = np.lib.stride_tricks.sliding_window_view(samples, N)[::HOP]
    power = np.abs(np.fft.rfft(windows * _WINDOW, axis=1)) ** 2
    total = power[:, _FLOOR:].sum(axis=1) + 1e-12
    in_band = power[:, _LOW : _HIGH + 1].sum(axis=1) + 1e-12
    peak = power[:, _LOW : _HIGH + 1].argmax(axis=1) + _LOW
    # The peak and two bins each side: a whistle wavers a little
    at_peak = np.take_along_axis(power, peak[:, None] + np.arange(-2, 3), axis=1).sum(axis=1)
    return Frames(peak * _BIN, at_peak / in_band, in_band / total, 10 * np.log10(total))


def side(left, right, freq):
    """How much louder a whistle at `freq` is on the left than on the right, dB. Minus: louder on the right."""
    power = np.abs(np.fft.rfft(np.stack([left, right]) * np.hanning(len(left)), axis=1)) ** 2
    near = np.abs(np.fft.rfftfreq(len(left), 1 / SR) - freq) < max(60, 2 * SR / len(left))
    at_left, at_right = power[:, near].sum(axis=1) + 1e-12
    return float(10 * np.log10(at_left / at_right))


def spectrum(samples, size=1024):
    """How strong each pitch from 2 to 5 kHz is over a whole whistle, dB: two whistles of different makes don't look alike."""
    samples = np.pad(samples, (0, max(0, size - len(samples))))
    windows = np.lib.stride_tricks.sliding_window_view(samples, size)[:: size // 2]
    power = (np.abs(np.fft.rfft(windows * np.hanning(size), axis=1)) ** 2).mean(axis=0)
    return 10 * np.log10(power[round(2000 * size / SR) : round(5000 * size / SR)] + 1e-12)


def find_whistles(freq, tone, band, level, low=3000, high=4500, min_tone=0.4, min_band=0.2, gap=0.1, shortest=0.2):
    """Runs of frames that sound like a whistle, joined when less than `gap` seconds apart.

    Anything shorter than `shortest` is dropped: in a gym that's a shoe squeaking, not a referee.
    """
    runs, own = [], level + 10 * np.log10(np.maximum(tone * band, 1e-12))
    for i in np.flatnonzero((tone > min_tone) & (band > min_band) & (freq >= low) & (freq <= high)):
        if runs and (i - runs[-1][-1]) * STEP < gap:
            runs[-1].append(i)
        else:
            runs.append([i])
    return [
        Whistle(float(run[0] * STEP), float((run[-1] + 1) * STEP), float(np.median(freq[run])), float(np.max(own[run])))
        for run in runs
        if (run[-1] + 1 - run[0]) * STEP >= shortest
    ]
