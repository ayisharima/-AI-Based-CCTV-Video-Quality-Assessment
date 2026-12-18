"""Backlight / direct sunlight (too much contrast for the camera).

Diagnose: a window or the sun blows part of the picture out to white while the rest is
too dark, so the brightness histogram has two separate humps. The score uses
  - the share of near-white pixels   (needed: no bright area = not this problem)
  - the share of very dark pixels
  - how clearly the histogram has two separate peaks
A picture that is only dark scores near 0 here; that is the lighting module's job.
The score is then multiplied by a brightness gate: 1 at a mean grey of 105 or below, 0 at 140
or above. An overexposed picture also has a lot of white but a BRIGHT mean, and it was flagged
as backlight before the gate (14 of the 15 overexposed test clips). The gate is the mirror of
the overexposure module's mean term, so the two warnings split the bright-white pictures
between them. Every backlit test clip has a mean of 103 or below, so its score is unchanged.

Fix = exposure FUSION (Mertens): blend a darker copy (tames the bright area), the frame
itself and a brighter copy (lifts the shadows), keeping the best-exposed parts of each.
It cannot bring back detail that is already pure white in the source, only tone it down.

Stability: both copies' strengths come from SLOW running averages (observe), not from the
current frame alone, so the fix does not pulse when a person walks into the bright area.

TODO for the owner:
  - calibrate BRIGHT_FULL / DARK_FULL / the threshold on real backlit footage
  - tile-based check so a small bright lamp does not count like a window
  - try local tone mapping as a faster alternative to fusion
"""
import cv2
import numpy as np
from .base import ProblemModule, Diagnosis

NEAR_WHITE = 240        # same cut as the lighting module
VERY_DARK = 40
BRIGHT_FULL = 0.15      # this share of near-white pixels counts as "fully blown out"
DARK_FULL = 0.30        # this share of very dark pixels counts as "fully too dark"
PEAK_GAP_BINS = 20      # two histogram peaks must be at least 20 x 4 = 80 grey levels apart
MIN_PEAK_RATIO = 0.10   # the smaller peak must be at least this high vs the larger one
BRIGHT_MEAN = (105.0, 140.0)  # brightness gate: 1 at mean grey <= 105, 0 at >= 140 (overexposure, not backlight)
DARK_COPY_MIN_GAIN = 0.55   # darker copy: gain goes down to this when fully blown out
BRIGHT_COPY_MIN_GAMMA = 0.5 # brighter copy: gamma goes down to this when fully too dark


def _shares(gray):
    return float((gray > NEAR_WHITE).mean()), float((gray < VERY_DARK).mean())


def _bimodality(gray):
    """0 = one hump, 1 = two clearly separate humps with an empty valley between them."""
    hist = np.bincount((gray // 4).ravel(), minlength=64).astype(np.float64)
    hist /= max(hist.sum(), 1.0)
    k = np.exp(-0.5 * (np.arange(-6, 7) / 2.0) ** 2)
    hist = np.convolve(np.pad(hist, 6, mode="reflect"), k / k.sum(), mode="valid")
    peaks = [i for i in range(64) if hist[i] >= hist[max(i - 1, 0)] and hist[i] >= hist[min(i + 1, 63)]]
    if len(peaks) < 2:
        return 0.0
    p1 = max(peaks, key=lambda i: hist[i])
    far = [i for i in peaks if abs(i - p1) >= PEAK_GAP_BINS]
    if not far:
        return 0.0
    p2 = max(far, key=lambda i: hist[i])
    small = min(hist[p1], hist[p2])
    if small < MIN_PEAK_RATIO * max(hist[p1], hist[p2]):
        return 0.0
    lo, hi = sorted((p1, p2))
    valley = float(hist[lo:hi + 1].min())
    return float(np.clip(1.0 - valley / small, 0.0, 1.0))


class ExposureModule(ProblemModule):
    name = "exposure"

    def __init__(self):
        self._merge = cv2.createMergeMertens()      # created once, reused for every frame
        self.reset()

    def reset(self):
        self._bright = None
        self._dark = None

    def observe(self, frame):
        small = cv2.resize(frame, (160, 90))
        b, d = _shares(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY))
        if self._bright is None:
            self._bright, self._dark = b, d
        else:
            self._bright = 0.95 * self._bright + 0.05 * b
            self._dark = 0.95 * self._dark + 0.05 * d

    def diagnose(self, frame):
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        bright, dark = _shares(gray)
        bimodal = _bimodality(gray)
        b_term = float(np.clip(bright / BRIGHT_FULL, 0.0, 1.0))
        d_term = float(np.clip(dark / DARK_FULL, 0.0, 1.0))
        mean = float(gray.mean())
        gate = float(np.clip((BRIGHT_MEAN[1] - mean) / (BRIGHT_MEAN[1] - BRIGHT_MEAN[0]), 0.0, 1.0))
        score = b_term * (0.5 + 0.25 * d_term + 0.25 * bimodal) * gate
        return Diagnosis(self.name, float(np.clip(score, 0.0, 1.0)), {
            "bright_share": round(bright, 3),
            "dark_share": round(dark, 3),
            "bimodality": round(bimodal, 2),
            "mean_brightness": round(mean, 1),
        })

    def _strengths(self, frame):
        if self._bright is None:                      # correct() called without observe()
            self.observe(frame)
        gain = 1.0 - (1.0 - DARK_COPY_MIN_GAIN) * float(np.clip(self._bright / BRIGHT_FULL, 0.0, 1.0))
        gamma = 1.0 - (1.0 - BRIGHT_COPY_MIN_GAMMA) * float(np.clip(self._dark / DARK_FULL, 0.0, 1.0))
        return gain, gamma

    def correct(self, frame):
        gain, gamma = self._strengths(frame)
        darker = cv2.convertScaleAbs(frame, alpha=gain)            # a gain, so white 255 comes down too
        lut = np.array([((i / 255.0) ** gamma) * 255 for i in range(256)], dtype=np.uint8)
        brighter = cv2.LUT(frame, lut)
        fused = self._merge.process([darker, frame, brighter])
        return np.clip(fused * 255.0, 0, 255).astype(np.uint8)
