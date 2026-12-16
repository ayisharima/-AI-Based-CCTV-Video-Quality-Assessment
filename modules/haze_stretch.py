"""Haze rival fix: plain CONTRAST STRETCH (auto levels), smoothed over time.

A comparison candidate for modules/haze.py (dark channel prior). Same diagnosis as the haze
module, the simplest possible fix: per colour channel, the 1st percentile is mapped to 0
and the 99th to 255 with one straight line (a lookup table). Per channel, so a grey or
coloured fog cast is also removed. It treats the whole picture the same: near and far
(thin and thick fog) get the same stretch, which is what the dark channel method does not.
It is here to show whether the dark channel method beats something trivial.

Stability: the black and white points are SLOW running averages (observe, on a 160x90
thumbnail), so a person in a white shirt walking through does not make the picture pulse.
"""
import cv2
import numpy as np
from .base import ProblemModule
from .haze import HazeModule

LOW_PCT, HIGH_PCT = 1.0, 99.0
MIN_RANGE = 32.0        # never stretch a channel by more than 255 / 32 = 8x
SMOOTH = 0.95           # running average: 0.95 old + 0.05 new, as in lighting.py


class HazeStretchModule(ProblemModule):
    name = "haze_stretch"
    diagnose = HazeModule.diagnose              # same score as the haze module

    def __init__(self):
        self.reset()

    def reset(self):
        self._lo = None
        self._hi = None

    @staticmethod
    def _points(frame):
        small = cv2.resize(frame, (160, 90), interpolation=cv2.INTER_AREA).reshape(-1, 3)
        return np.percentile(small, LOW_PCT, axis=0), np.percentile(small, HIGH_PCT, axis=0)

    def observe(self, frame):
        lo, hi = self._points(frame)
        if self._lo is None:
            self._lo, self._hi = lo, hi
        else:
            self._lo = SMOOTH * self._lo + (1 - SMOOTH) * lo
            self._hi = SMOOTH * self._hi + (1 - SMOOTH) * hi

    def correct(self, frame):
        lo, hi = (self._lo, self._hi) if self._lo is not None else self._points(frame)
        x = np.arange(256, dtype=np.float32)
        chans = []
        for c, (l, h) in enumerate(zip(lo, hi)):
            rng = max(float(h - l), MIN_RANGE)
            lut = np.clip((x - float(l)) * 255.0 / rng, 0, 255).astype(np.uint8)
            chans.append(cv2.LUT(frame[..., c], lut))
        return cv2.merge(chans)
