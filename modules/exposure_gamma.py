"""Backlight rival fix (b): plain GAMMA toward mean brightness 110.

A comparison candidate for modules/exposure.py (exposure fusion). Same diagnosis as the
exposure module (same problem, same score), different fix: one global gamma curve that moves
the picture's mean brightness toward 110, like the lighting module's fix.

Stability: the gamma comes from a SLOW running average of brightness (observe), so a person
walking through the bright window does not make the picture pulse. As in lighting.py the
average is never allowed to make the fix brighter than this frame needs.
Brightening only (gamma 0.4 to 1.0): it never darkens, so it cannot tame the bright window.
"""
import cv2
import numpy as np
from .base import ProblemModule
from .exposure import ExposureModule

TARGET = 110.0


class ExposureGammaModule(ProblemModule):
    name = "exposure_gamma"
    diagnose = ExposureModule.diagnose          # same score as the exposure module

    def __init__(self):
        self.reset()

    def reset(self):
        self._mean = None

    def observe(self, frame):
        small = cv2.resize(frame, (160, 90))
        m = float(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY).mean())
        self._mean = m if self._mean is None else 0.95 * self._mean + 0.05 * m

    def correct(self, frame):
        now = float(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY).mean())
        mean = max(max(self._mean, now) if self._mean is not None else now, 1.0)
        gamma = float(np.clip(np.log(TARGET / 255) / np.log(mean / 255), 0.4, 1.0))
        lut = np.array([((i / 255.0) ** gamma) * 255 for i in range(256)], dtype=np.uint8)
        return cv2.LUT(frame, lut)
