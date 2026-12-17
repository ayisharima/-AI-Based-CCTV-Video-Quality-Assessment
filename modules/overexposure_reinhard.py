"""Rival overexposure fix (b): Reinhard-style highlight compression (Reinhard et al. 2002) on
luminance only. On the LAB L channel (a and b, the colours, are kept):
    Y      = linear luminance from L
    Lm     = k * Y                     k = key / log-average luminance in Reinhard's paper
    Lwhite = k                         (input white maps to output white)
    Yout   = Lm * (1 + Lm / Lwhite^2) / (1 + Lm)
k = 1 leaves the picture unchanged; a smaller k darkens it and compresses the highlights by
the 1 / (1 + Lm) shoulder. Reinhard's fixed key (0.18 / log-average) BRIGHTENED a dark
overexposed scene (clip1 hard, mean 125 -> 132), so here k is solved, like the other two
fixes, so that the mean of the smoothed brightness histogram comes down to 110 (k <= 1:
darkening only). Same diagnosis and the same slow running histogram as `overexposure`, so
only the curve shape differs (RESULTS_overexposure.md)."""
import cv2
import numpy as np
from .overexposure import OverexposureModule, TARGET_MEAN, _LIN, _to_srgb

MIN_LOG2_K = -4.0
_LSTAR = np.arange(256) * 100.0 / 255.0
_Y = np.where(_LSTAR > 8.0, ((_LSTAR + 16.0) / 116.0) ** 3, _LSTAR / 903.3)


def _y_to_l8(y):
    y = np.clip(y, 0.0, 1.0)
    lstar = np.where(y > 0.008856, 116.0 * np.cbrt(y) - 16.0, 903.3 * y)
    return np.clip(np.round(lstar * 255.0 / 100.0), 0, 255).astype(np.uint8)


class OverexposureReinhardModule(OverexposureModule):
    name = "overexposure_reinhard"

    def __init__(self, target_mean=TARGET_MEAN):
        super().__init__(target_mean=target_mean)

    @staticmethod
    def _tone(y, log2_k):
        k = 2.0 ** log2_k
        lm = k * y
        return lm * (1 + lm / (k * k)) / (1 + lm)

    def _solve(self, hist):
        """log2 k so that the mean grey after the curve is target_mean (grey ~ sRGB of Y)."""
        mean_after = lambda lk: float((_to_srgb(self._tone(_LIN, lk)) * hist).sum())
        if mean_after(0.0) <= self.target_mean:
            return 0.0
        lo, hi = MIN_LOG2_K, 0.0
        for _ in range(25):
            mid = 0.5 * (lo + hi)
            lo, hi = (lo, mid) if mean_after(mid) > self.target_mean else (mid, hi)
        return 0.5 * (lo + hi)

    def _curve(self, log2_k):
        return _y_to_l8(self._tone(_Y, log2_k))

    def _apply(self, frame, lut):
        lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
        lab[:, :, 0] = cv2.LUT(lab[:, :, 0], lut)
        return cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)
