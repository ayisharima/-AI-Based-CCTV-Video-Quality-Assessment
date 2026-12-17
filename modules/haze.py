"""Haze / fog.

Diagnose: haze adds a grey "airlight" veil:  I = J * t + A * (1 - t).  That does three things
at once, and the score needs ALL THREE, so a plain white wall or an overcast sky that shares
the frame with a normal scene is not flagged:
  - dark channel mean goes UP    (even the darkest spots are lifted toward A)
  - contrast spread goes DOWN    (P95 - P5 of grey is squeezed by t)
  - saturation goes DOWN         (colours are mixed with grey)
  - black level goes UP          (1st percentile of min(B, G, R): fog leaves no true black)
      score = min(ramp(dc), ramp(spread), ramp(sat), ramp(black))
The black level was added after an overexposed white room (clip4 at +1.5 / +2.2 stops)
passed the first three: overexposure lifts dark pixels far less than fog does.

Fix = dark channel prior dehazing (He, Sun, Tang 2009), with:
  - airlight A from the brightest 0.1% of the dark channel (mean colour, clipped pixels ignored)
  - rough transmission t = 1 - OMEGA * darkchannel(I / A)
  - "tolerance" sky/bright-area guard: pixels close to A get t raised toward 1, so the sky
    and white walls are not darkened or made blotchy
  - guided filter (He 2013) with the CURRENT frame as guide: edges follow moving people,
    no halos or ghost outlines. Fast version (He & Sun 2015): coefficients on the 320-wide
    grid, applied to the 640-wide guide. Plain boxFilter code, no opencv-contrib needed
  - t >= T_MIN so noise is multiplied by at most 1 / T_MIN
  - STRENGTH: only part of the way to the fully dehazed frame,
    out = input + STRENGTH * (dehazed - input)
  - CHROMA_SIGMA: the colour channels (a, b in LAB) of the result are Gaussian-smoothed,
    the brightness channel (L) is kept sharp
Estimation runs on a frame scaled to 640 wide; the recovery runs at full size.
Why the last three: dehazing multiplies every difference from the airlight by 1/t, including
the blocky colour noise and colour smears of the source's compression (worst around moving
people). A higher floor, a partial blend and colour-only smoothing keep those down while the
brightness detail stays sharp (RESULTS_haze.md, Experiment 11).

Stability: A and the rough transmission map are SLOW running averages kept in observe()
(on a 320-wide grid). correct() only reads them, so the skip-rule test calls do not change
anything and the strength of the fix does not pulse.

TODO for the owner:
  - calibrate the ramps and threshold on REAL fog footage (so far fake haze only)
  - test the sky guard on a clip with sky (none of the current clips has sky)
"""
import cv2
import numpy as np
from .base import ProblemModule, Diagnosis

# --- diagnose ---  (tuned on fake-haze clips 1-4 + clip new; clip5 held out)
DIAG_W = 320
DIAG_PATCH = 7                       # dark-channel patch at 320 wide
DC_RAMP = (0.37, 0.48)               # dark channel mean (0..1): 0 at 0.37, 1 at 0.48
SPREAD_RAMP = (0.62, 0.52)           # P95 - P5 of grey (0..1): 0 at 0.62, 1 at 0.52 (LOWER = hazier)
SAT_RAMP = (0.40, 0.22)              # mean HSV saturation (0..1): 0 at 0.40, 1 at 0.22 (LOWER = hazier)
BLACK_RAMP = (0.11, 0.20)            # 1st percentile of min(B,G,R) (0..1): 0 at 0.11, 1 at 0.20

# --- correct ---
WORK_W = 640                         # transmission is estimated at this width
STATE_W = 320                        # running-average grid for the rough transmission
PATCH = 15                           # dark-channel patch at 640 wide (He et al.)
OMEGA = 0.85                         # keep a little haze on far objects (He uses 0.95)
TOLERANCE_K = 35.0                   # grey levels: pixels this close to A are left almost alone
T_MIN = 0.35                         # was 0.25: at most 1 / 0.35 = 2.9x amplification
STRENGTH = 0.8                       # 1.0 = fully dehazed, 0.0 = no change
CHROMA_SIGMA = 2.5                   # px, Gaussian on LAB a and b of the result (0 = off)
GF_RADIUS = 40                       # guided filter radius at 640 wide
GF_EPS = 1e-3
A_SMOOTH = 0.95                      # running averages: 0.95 old + 0.05 new (per frame)
T_SMOOTH = 0.90
UPDATE_EVERY = 5                     # estimate A and t only every N-th frame (1 = every frame).
                                     # 5: 3x faster at 1080p, no measurable quality loss (RESULTS_haze.md, Exp. 10).
                                     # With N > 1 the refined map and the full-size recovery maps
                                     # are reused until the next update; the running averages are
                                     # rescaled so they still react over the same number of seconds.
CLIPPED = 250


def _ramp(x, a, b):
    return float(np.clip((x - a) / (b - a), 0.0, 1.0))


def _resize_w(frame, width):
    h, w = frame.shape[:2]
    if w == width:
        return frame
    return cv2.resize(frame, (width, max(1, int(round(h * width / w)))), interpolation=cv2.INTER_AREA)


def dark_channel(img, patch):
    """Per-pixel minimum over the colour channels, then a minimum over a patch x patch window."""
    b, g, r = cv2.split(img)
    return cv2.erode(cv2.min(cv2.min(b, g), r), cv2.getStructuringElement(cv2.MORPH_RECT, (patch, patch)))


def haze_features(frame):
    small = _resize_w(frame, DIAG_W)
    dc = float(dark_channel(small, DIAG_PATCH).mean()) / 255.0
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    p5, p95 = np.percentile(gray, (5, 95))
    spread = float(p95 - p5) / 255.0
    sat = float(cv2.cvtColor(small, cv2.COLOR_BGR2HSV)[..., 1].mean()) / 255.0
    b, g, r = cv2.split(small)
    black = float(np.percentile(cv2.min(cv2.min(b, g), r), 1)) / 255.0
    return dc, spread, sat, black


def guided_filter(guide, src, radius, eps):
    """He, Sun, Tang (2013), grey guide. Both inputs float32 in 0..1."""
    k = (2 * radius + 1, 2 * radius + 1)
    box = lambda x: cv2.boxFilter(x, -1, k, borderType=cv2.BORDER_REFLECT)
    m_i, m_p = box(guide), box(src)
    var_i = box(guide * guide) - m_i * m_i
    cov_ip = box(guide * src) - m_i * m_p
    a = cov_ip / (var_i + eps)
    b = m_p - a * m_i
    return box(a) * guide + box(b)


def fast_guided_filter(guide, src_small, radius, eps):
    """He & Sun (2015) fast guided filter: the coefficients a, b are computed on the small
    grid of src_small, enlarged, and applied to the full-detail guide, so edges still follow
    the guide. guide float32 0..1 (h, w); src_small float32 on a smaller grid."""
    hs, ws = src_small.shape
    g_small = cv2.resize(guide, (ws, hs), interpolation=cv2.INTER_AREA)
    k = (2 * radius + 1, 2 * radius + 1)
    box = lambda x: cv2.boxFilter(x, -1, k, borderType=cv2.BORDER_REFLECT)
    m_i, m_p = box(g_small), box(src_small)
    var_i = box(g_small * g_small) - m_i * m_i
    cov_ip = box(g_small * src_small) - m_i * m_p
    a = cov_ip / (var_i + eps)
    b = m_p - a * m_i
    h, w = guide.shape
    a = cv2.resize(box(a), (w, h), interpolation=cv2.INTER_LINEAR)
    b = cv2.resize(box(b), (w, h), interpolation=cv2.INTER_LINEAR)
    return a * guide + b


def estimate_airlight(img, dc):
    """Mean colour of the 0.1% of pixels with the highest dark channel, clipped pixels ignored."""
    flat_dc = dc.ravel().astype(np.int16)
    pix = img.reshape(-1, 3).astype(np.float32)
    ok = pix.max(axis=1) < CLIPPED
    if ok.sum() >= 10:
        flat_dc = np.where(ok, flat_dc, -1)
    n = max(10, flat_dc.size // 1000)
    idx = np.argpartition(flat_dc, -n)[-n:]
    return pix[idx].mean(axis=0)


class HazeModule(ProblemModule):
    name = "haze"

    def __init__(self, update_every=UPDATE_EVERY, strength=STRENGTH, t_min=T_MIN, chroma_sigma=CHROMA_SIGMA):
        self.update_every = max(1, int(update_every))
        self.strength = float(np.clip(strength, 0.0, 1.0))
        self.t_min = float(t_min)
        self.chroma_sigma = float(chroma_sigma)
        self.reset()

    def reset(self):
        self._A = None
        self._t = None
        self._frames = 0          # frames seen by observe()
        self._updates = 0         # how many times A and t were re-estimated
        self._cache = None        # (key, maps) reused between updates when update_every > 1

    def observe(self, frame):
        self._frames += 1
        if self._t is not None and (self._frames - 1) % self.update_every:
            return                                  # not an update frame: keep A and t as they are
        self._updates += 1
        n = self.update_every
        a_keep, t_keep = A_SMOOTH ** n, T_SMOOTH ** n     # same time constant in frames
        small = _resize_w(frame, STATE_W)
        patch = max(3, PATCH * STATE_W // WORK_W) | 1
        dc = dark_channel(small, patch)
        a_now = estimate_airlight(small, dc)
        self._A = a_now if self._A is None else a_keep * self._A + (1 - a_keep) * a_now
        norm = small.astype(np.float32) / np.maximum(self._A, 1.0)
        t_now = 1.0 - OMEGA * dark_channel(norm, patch)
        if self._t is None or self._t.shape != t_now.shape:
            self._t = t_now
        else:
            self._t = t_keep * self._t + (1 - t_keep) * t_now

    def diagnose(self, frame):
        dc, spread, sat, black = haze_features(frame)
        d = _ramp(dc, *DC_RAMP)
        c = _ramp(spread, *SPREAD_RAMP)
        s = _ramp(sat, *SAT_RAMP)
        k = _ramp(black, *BLACK_RAMP)
        score = min(d, c, s, k)
        return Diagnosis(self.name, score, {
            "dark_channel": round(dc, 3), "contrast_spread": round(spread, 3),
            "saturation": round(sat, 3), "black_level": round(black, 3),
            "terms": [round(d, 2), round(c, 2), round(s, 2), round(k, 2)],
        })

    def transmission(self, frame):
        """Refined transmission at WORK_W (float32, t_min..1), and the airlight."""
        if self._t is None:
            self.observe(frame)
        work = _resize_w(frame, WORK_W)
        gray = cv2.cvtColor(work, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
        hs, ws = self._t.shape
        g_small = cv2.resize(gray, (ws, hs), interpolation=cv2.INTER_AREA)
        dist = np.abs(g_small * 255.0 - float(self._A.mean()))          # sky / bright-area guard
        t = np.minimum(np.maximum(TOLERANCE_K / np.maximum(dist, 1.0), 1.0) * self._t, 1.0)
        radius = max(1, GF_RADIUS * ws // WORK_W)
        t = fast_guided_filter(gray, t.astype(np.float32), radius, GF_EPS)
        return np.clip(t, self.t_min, 1.0), self._A

    def _maps(self, frame):
        t, a = self.transmission(frame)
        h, w = frame.shape[:2]
        s = (1.0 / t).astype(np.float32)
        # strength folded into the maps: input + k * (I*s - A*(s-1) - input) = I*(1 + k*(s-1)) - k*A*(s-1)
        k = self.strength
        sk = 1.0 + k * (s - 1.0)
        scale = cv2.resize(cv2.merge([sk, sk, sk]), (w, h), interpolation=cv2.INTER_LINEAR)
        offset = cv2.resize(k * (s[..., None] - 1.0) * a.astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR)
        return scale, offset

    def correct(self, frame):
        """J = (I - A) / t + A, written as I * s - A * (s - 1) with s = 1 / t, so the full-size
        work is two resizes, one multiply and one saturating subtract (speed at 1080p).
        With update_every > 1 the two full-size maps are computed once per update and reused
        (the guide is then the first frame corrected after that update)."""
        if self.update_every > 1:
            key = (self._updates, frame.shape)
            if self._cache is None or self._cache[0] != key:
                self._cache = (key, self._maps(frame))
            scale, offset = self._cache[1]
        else:
            scale, offset = self._maps(frame)
        out = cv2.multiply(frame, scale, dtype=cv2.CV_32F)
        out = cv2.subtract(out, offset, dtype=cv2.CV_8U)
        if self.chroma_sigma > 0:                   # smooth colour only, keep brightness sharp
            l, a, b = cv2.split(cv2.cvtColor(out, cv2.COLOR_BGR2LAB))
            a = cv2.GaussianBlur(a, (0, 0), self.chroma_sigma)
            b = cv2.GaussianBlur(b, (0, 0), self.chroma_sigma)
            out = cv2.cvtColor(cv2.merge((l, a, b)), cv2.COLOR_LAB2BGR)
        return out
