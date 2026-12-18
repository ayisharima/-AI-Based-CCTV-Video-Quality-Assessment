"""Noise / grain.

Fix = motion-adaptive TEMPORAL averaging: on a fixed camera the background is
still while the noise changes, so averaging the last few frames removes noise
without blurring. Where something moved, the current frame is kept (no ghosts).
"Moved" is judged against the noise of the frame itself (option A): the threshold is
MOVE_K x the median of the blurred difference (the typical noise), at least MOVE_MIN. A
fixed 15 grey levels missed slow, low-contrast motion (a glass door) on clean and dark
footage, which was then averaged into ghost images. Between the threshold and twice the
threshold the current frame is blended in gradually (option B), so there is no patchwork
of averaged and kept areas.
The first frames of a video (no history yet) use single-frame denoising.

Rule: noise is fixed BEFORE brightening (the routing 'order' column enforces this).

TODO for the owner:
  - estimate noise from the smoothest tiles so texture does not inflate it
  - tune MOVE_K / MOVE_MIN and the buffer length on real clips
  - single-frame denoising of the moved pixels
"""
from collections import deque

import cv2
import numpy as np
from .base import ProblemModule, Diagnosis

BUFFER = 5
MOVE_MIN = 3.0          # grey levels: the motion threshold never goes below this
MOVE_K = 1.6            # threshold = MOVE_K x median blurred difference (pure noise stays below
                        # about 1.4 x the median on still areas, at every noise level tested)


class NoiseModule(ProblemModule):
    name = "noise"

    def __init__(self):
        self.reset()

    def reset(self):
        self._buf = deque(maxlen=BUFFER)
        self._sum = None          # running sum of the frames in _buf (float32: exact for whole numbers)
        self._idle = 0            # frames since correct() was last called

    def observe(self, frame):
        if self._buf and self._buf[0].shape != frame.shape:      # new video size: start again
            self._buf.clear()
            self._sum = None
        if self._sum is not None and self._idle >= BUFFER:      # fix not in use: stop the sum, so
            self._sum = None                                     # observe() stays a plain copy
        if self._sum is not None and len(self._buf) == BUFFER:   # the oldest frame drops out
            cv2.subtract(self._sum, self._buf[0], dst=self._sum, dtype=cv2.CV_32F)
        self._buf.append(frame.copy())
        if self._sum is not None:
            cv2.add(self._sum, frame, dst=self._sum, dtype=cv2.CV_32F)
        self._idle += 1

    def diagnose(self, frame):
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY).astype(np.float64)
        h, w = gray.shape
        # Dark frames hide noise that the lighting fix will multiply. Judge the noise as it
        # would look after brightening (gain 1 = no change, at most 4x).
        gain = float(np.clip(110.0 / max(gray.mean(), 1.0), 1.0, 4.0))
        gray = gray * gain
        kernel = np.array([[1, -2, 1], [-2, 4, -2], [1, -2, 1]], dtype=np.float64)
        resp = cv2.filter2D(gray, -1, kernel)[1:-1, 1:-1]
        # Immerkaer (1996) fast noise-variance estimate
        sigma = float(np.sqrt(np.pi / 2.0) * np.abs(resp).sum() / (6.0 * (w - 2) * (h - 2)))
        score = float(np.clip((sigma - 2.0) / 18.0, 0.0, 1.0))
        return Diagnosis(self.name, score, {"noise_sigma": round(sigma, 2), "brightening_gain": round(gain, 2)})

    def correct(self, frame):
        if len(self._buf) < 3:
            return cv2.fastNlMeansDenoisingColored(frame, None, 6, 6, 7, 21)
        if self._sum is None:                                    # (re)build the running sum on first use
            self._sum = np.zeros(frame.shape, np.float32)
            for f in self._buf:
                cv2.add(self._sum, f, dst=self._sum, dtype=cv2.CV_32F)
        self._idle = 0
        n = 1.0 / len(self._buf)
        mean = cv2.multiply(self._sum, (n, n, n, 0))              # running sum: no 5-frame stack per call
        # OpenCV calls on whole images below (multi-threaded, no numpy broadcasting copies)
        g_f = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY).astype(np.float32)
        d = cv2.blur(cv2.absdiff(g_f, cv2.cvtColor(mean, cv2.COLOR_BGR2GRAY)), (7, 7))  # noise averages out, motion stays
        t = max(MOVE_MIN, MOVE_K * float(np.median(d[::4, ::4])))  # the frame's own noise level
        keep = cv2.multiply(cv2.subtract(d, t), 1.0 / t)          # 0 below t, 1 at 2t: soft, no patchwork
        cv2.threshold(keep, 1.0, 1.0, cv2.THRESH_TRUNC, dst=keep)
        cv2.max(keep, 0.0, dst=keep)
        keep = cv2.dilate(keep, np.ones((9, 9), np.uint8))       # also keep the edges of moving things
        moved = cv2.subtract(frame, mean, dtype=cv2.CV_32F)       # out = mean + keep x (frame - mean)
        cv2.multiply(moved, cv2.merge((keep, keep, keep)), dst=moved)
        return cv2.add(mean, moved, dtype=cv2.CV_8U)              # rounds and saturates to 0..255
