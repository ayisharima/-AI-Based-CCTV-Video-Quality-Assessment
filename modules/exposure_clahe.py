"""Backlight rival fix (c): CLAHE on the L channel of LAB, smoothed over time.

A comparison candidate for modules/exposure.py (exposure fusion). Same diagnosis as the
exposure module, different fix: local contrast equalisation (CLAHE, clip limit 2, 8x8 tiles)
on lightness only, so colours are kept.

Stability: plain CLAHE re-decides every tile on every frame, which made the picture pulse in
our stress test (see USE_CLAHE in lighting.py). Here CLAHE is run in observe() and only its
EFFECT is kept: the ratio "CLAHE lightness / original lightness" on a 160x90 grid, blurred,
as a SLOW running average. correct() multiplies the frame's lightness by that smoothed ratio.
So this is temporally smoothed CLAHE: fine contrast inside a 4x4-pixel grid cell is not
reproduced exactly, and something that moves quickly gets the gain of what was there before.
"""
import cv2
import numpy as np
from .base import ProblemModule
from .exposure import ExposureModule

GRID = (160, 90)        # gain map resolution (width, height)
SMOOTH = 0.95           # running average: 0.95 old + 0.05 new, as in lighting.py


class ExposureClaheModule(ProblemModule):
    name = "exposure_clahe"
    diagnose = ExposureModule.diagnose          # same score as the exposure module

    def __init__(self):
        self._clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        self.reset()

    def reset(self):
        self._gain = None

    def _frame_gain(self, frame):
        l = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)[..., 0]
        lc = self._clahe.apply(l)
        small = cv2.resize(l, GRID, interpolation=cv2.INTER_AREA).astype(np.float32)
        small_c = cv2.resize(lc, GRID, interpolation=cv2.INTER_AREA).astype(np.float32)
        return cv2.GaussianBlur((small_c + 1.0) / (small + 1.0), (0, 0), 1.0)

    def observe(self, frame):
        g = self._frame_gain(frame)
        self._gain = g if self._gain is None else SMOOTH * self._gain + (1 - SMOOTH) * g

    def correct(self, frame):
        gain = self._gain if self._gain is not None else self._frame_gain(frame)
        lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
        full = cv2.resize(gain, (frame.shape[1], frame.shape[0]), interpolation=cv2.INTER_LINEAR)
        lab[..., 0] = np.clip(lab[..., 0].astype(np.float32) * full, 0, 255).astype(np.uint8)
        return cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)
