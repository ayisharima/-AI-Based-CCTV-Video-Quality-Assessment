"""Overexposure / direct sunlight (the camera lets in too much light).

Diagnose: too much light makes the whole picture bright AND pushes a large part of it to
white. The score needs BOTH, measured on the frame scaled to 320 wide:
  - near-white share     (grey >= 240; same cut as the exposure module)
  - mean brightness      (grey, 0-255)
      score = min(ramp(near-white share), ramp(mean brightness))
Why both: a backlit picture also has a lot of white (the window) but a dark mean; a hazy or
pale picture has a bright mean but almost no pure white.
Contrast spread (P95 - P5) is reported in the details but NOT in the score: on 3 of the 4
tuning clips overexposure leaves the spread the same or raises it (the shadows lift while
P95 is already near the top), and hazy clips have the lowest spread of all.
The details also report how much is clipped (any channel >= 250) and pure white (all three
channels >= 250): no fix can bring back what is there, the dashboard should say so.

Fix = undo part of the exposure in LINEAR light, as one tone curve (cv2.LUT, same curve on
B, G, R):  sRGB -> linear -> x 2^-s -> sRGB.  s (stops) is chosen so the mean of the
UNCLIPPED pixels comes down to TARGET_MEAN, at most MAX_STOPS. Pixels that are already
clipped (>= 250) cannot be recovered; CLIP_MODE says what happens to them:
  - "keep": they are mapped to CLIP_OUT (240), and a smooth shoulder from KNEE up to the
    clip point joins the darkened highlights to them, so blown areas stay bright instead of
    turning into flat grey patches
  - "pull": they follow the same curve as everything else (white becomes 2^-s light: grey)
The test clips were made with exactly the forward version of this curve, so on them this
fix is the best case (see RESULTS_overexposure.md).

Stability: the curve comes from a SLOW running average of the brightness histogram (observe,
on a 160-wide copy); correct() only reads it, so the skip-rule test calls change nothing and
the fix does not pulse when a bright object passes. The curve is rebuilt only when s moves.

TODO for the owner:
  - calibrate on REAL overexposed footage (so far simulated clips only)
  - test on a scene with sky: a normal sunny outdoor view may look like this to the score
"""
import cv2
import numpy as np
from .base import ProblemModule, Diagnosis

# --- diagnose ---  (tuned on simulated clips 1, 3, 4, 5; clip2 held out)
DIAG_W = 320
NEAR_WHITE = 240
CLIPPED = 250
WHITE_RAMP = (0.05, 0.20)            # near-white share: 0 at 0.05, 1 at 0.20
MEAN_RAMP = (105.0, 140.0)           # mean grey: 0 at 105, 1 at 140

# --- correct ---
STATE_W = 160                        # running histogram is kept on this small copy
SMOOTH = 0.95                        # 0.95 old + 0.05 new per frame
TARGET_MEAN = 110.0                  # unclipped pixels are brought down to this mean
MAX_STOPS = 2.5
KNEE = 200                           # "keep" mode: shoulder starts here
CLIP_OUT = 240                       # "keep" mode: clipped pixels end here (still counts as near-white)
REBUILD_STEP = 0.01                  # stops: rebuild the curve only when s moves this much

_X = np.arange(256) / 255.0
_LIN = np.where(_X <= 0.04045, _X / 12.92, ((_X + 0.055) / 1.055) ** 2.4)


def _ramp(x, a, b):
    return float(np.clip((x - a) / (b - a), 0.0, 1.0))


def _resize_w(frame, width):
    h, w = frame.shape[:2]
    if w == width:
        return frame
    return cv2.resize(frame, (width, max(1, int(round(h * width / w)))), interpolation=cv2.INTER_AREA)


def _to_srgb(lin):
    lin = np.clip(lin, 0.0, 1.0)
    return np.where(lin <= 0.0031308, lin * 12.92, 1.055 * np.power(lin, 1 / 2.4) - 0.055) * 255.0


def over_features(frame):
    """(near-white share, mean grey, contrast spread 0..1, clipped share, pure-white share)."""
    small = _resize_w(frame, DIAG_W)
    g = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    p5, p95 = np.percentile(g, (5, 95))
    hi = small >= CLIPPED
    return (float((g >= NEAR_WHITE).mean()), float(g.mean()), float(p95 - p5) / 255.0,
            float(hi.any(axis=2).mean()), float(hi.all(axis=2).mean()))


def exposure_curve(stops, clip_mode="keep"):
    """The 256-entry tone curve of the main fix (uint8)."""
    y = _to_srgb(_LIN * 2.0 ** -stops)
    if clip_mode == "keep" and stops > 0:
        end = y[CLIPPED]
        u = np.clip((np.arange(256) - KNEE) / float(CLIPPED - KNEE), 0.0, 1.0)
        y = y + max(CLIP_OUT - end, 0.0) * (u * u * (3 - 2 * u))        # smoothstep shoulder
        y[CLIPPED:] = max(CLIP_OUT, end)
    return np.clip(np.round(y), 0, 255).astype(np.uint8)


class OverexposureModule(ProblemModule):
    name = "overexposure"

    def __init__(self, clip_mode="pull", target_mean=TARGET_MEAN):
        self.clip_mode = clip_mode
        self.target_mean = target_mean
        self.reset()

    def reset(self):
        self._hist = None
        self._param = None          # cached curve parameter (stops, gamma, ...)
        self._lut = None

    def observe(self, frame):
        g = cv2.cvtColor(_resize_w(frame, STATE_W), cv2.COLOR_BGR2GRAY)
        h = np.bincount(g.ravel(), minlength=256).astype(np.float64)
        h /= h.sum()
        self._hist = h if self._hist is None else SMOOTH * self._hist + (1 - SMOOTH) * h

    def diagnose(self, frame):
        white, mean, spread, clipped, pure = over_features(frame)
        score = min(_ramp(white, *WHITE_RAMP), _ramp(mean, *MEAN_RAMP))
        return Diagnosis(self.name, float(score), {
            "near_white_share": round(white, 3),
            "mean_brightness": round(mean, 1),
            "contrast_spread": round(spread, 3),
            "clipped_share": round(clipped, 3),        # any channel >= 250: cannot be recovered
            "white_out_share": round(pure, 3),         # all three channels >= 250
        })

    # --- the curve: rivals override _solve and _curve ---
    def _solve(self, hist):
        """Stops so that the mean of the unclipped pixels after the curve is target_mean."""
        h = hist[:CLIPPED]
        if h.sum() < 1e-6:
            return 0.0
        h = h / h.sum()
        mean_after = lambda s: float((_to_srgb(_LIN[:CLIPPED] * 2.0 ** -s) * h).sum())
        if mean_after(0.0) <= self.target_mean:
            return 0.0
        lo, hi = 0.0, MAX_STOPS
        for _ in range(25):
            mid = 0.5 * (lo + hi)
            lo, hi = (mid, hi) if mean_after(mid) > self.target_mean else (lo, mid)
        return 0.5 * (lo + hi)

    def _curve(self, param):
        return exposure_curve(param, self.clip_mode)

    def _apply(self, frame, lut):
        return cv2.LUT(frame, lut)

    def current_param(self):
        return self._param

    def correct(self, frame):
        if self._hist is None:                       # correct() called without observe()
            self.observe(frame)
        p = self._solve(self._hist)
        if self._lut is None or abs(p - self._param) >= REBUILD_STEP:
            self._param, self._lut = p, self._curve(p)
        return self._apply(frame, self._lut)
