"""Rival overexposure fix (a): one gamma curve on all channels, out = 255 * (in / 255) ^ gamma,
with gamma (>= 1, darkening only) chosen so the mean of the smoothed brightness histogram
comes down to 110. Pure white stays 255. Same diagnosis and the same slow running histogram
as `overexposure`, so only the fix differs (RESULTS_overexposure.md)."""
import numpy as np
from .overexposure import OverexposureModule, TARGET_MEAN

MAX_GAMMA = 4.0
_X = np.arange(256) / 255.0


class OverexposureGammaModule(OverexposureModule):
    name = "overexposure_gamma"

    def __init__(self, target_mean=TARGET_MEAN):
        super().__init__(target_mean=target_mean)

    def _solve(self, hist):
        mean_after = lambda g: float((255.0 * _X ** g * hist).sum())
        if mean_after(1.0) <= self.target_mean:
            return 1.0
        lo, hi = 1.0, MAX_GAMMA
        for _ in range(25):
            mid = 0.5 * (lo + hi)
            lo, hi = (mid, hi) if mean_after(mid) > self.target_mean else (lo, mid)
        return 0.5 * (lo + hi)

    def _curve(self, gamma):
        return np.clip(np.round(255.0 * _X ** gamma), 0, 255).astype(np.uint8)
