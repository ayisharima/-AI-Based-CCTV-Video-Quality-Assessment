"""Make a BACKLIT test clip: a bright "window" on one side, the rest of the scene too dark.

Usage:   python make_backlight_clip.py samples/clip1.mov samples/clip1_backlit.mov
Levels:  python make_backlight_clip.py in.mov out.mov --level hard
           mild   = window x1.7, rest x0.5
           medium = window x2.1, rest x0.4
           hard   = window x2.5, rest x0.15, plus sensor-like noise (sigma 4, like make_hard_dark.py)
         Without --level: window x2.5, rest x0.3, no noise (the original default).
Optional: python make_backlight_clip.py in.mov out.mov 0.35 2.5 0.3
          (window width as a fraction of the frame, window gain, gain for the rest;
           these override the level's values)
The output is 640 wide, keeps the source fps and is capped at 20 seconds. The window is one
fixed soft-edged rectangle on the left side, like a camera facing a bright window or doorway.
Needs ffmpeg on the PATH. The clip is saved at high quality so the effect survives compression.
"""
import subprocess
import sys

import cv2
import numpy as np

LEVELS = {                       # window gain, rest gain, noise sigma
    "mild": (1.7, 0.5, 0.0),
    "medium": (2.1, 0.4, 0.0),
    "hard": (2.5, 0.15, 4.0),
}

args, level = [], None
it = iter(sys.argv[1:])
for a in it:
    if a == "--level":
        level = next(it, None)
    elif a.startswith("--level="):
        level = a.split("=", 1)[1]
    else:
        args.append(a)
if len(args) < 2 or (level is not None and level not in LEVELS):
    sys.exit(__doc__)
win_gain, rest_gain, sigma = LEVELS[level] if level else (2.5, 0.3, 0.0)
src, dst = args[0], args[1]
win_frac = float(args[2]) if len(args) > 2 else 0.35            # window width / frame width
win_gain = float(args[3]) if len(args) > 3 else win_gain        # brightness inside the window
rest_gain = float(args[4]) if len(args) > 4 else rest_gain      # brightness everywhere else
OUT_W, MAX_SECONDS = 640, 20

cap = cv2.VideoCapture(src)
if not cap.isOpened():
    sys.exit(f"Could not open {src}")
fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
src_w, src_h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
w = OUT_W
h = int(round(src_h * OUT_W / src_w / 2)) * 2                   # keep aspect, even height for yuv420p
max_frames = int(round(fps * MAX_SECONDS))

# One fixed mask: 1.0 inside the window, 0.0 outside, blurred so the edge is soft.
mask = np.zeros((h, w), np.float32)
margin = int(0.04 * w)
x0, x1 = margin, margin + int(win_frac * w)
y0, y1 = int(0.08 * h), int(0.75 * h)
mask[y0:y1, x0:x1] = 1.0
mask = cv2.GaussianBlur(mask, (0, 0), sigmaX=0.03 * w)
gain = (rest_gain + (win_gain - rest_gain) * mask)[:, :, None]  # per-pixel multiplier, shape (h, w, 1)

cmd = ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}",
       "-r", str(fps), "-i", "-", "-an", "-vcodec", "libx264", "-crf", "10", "-pix_fmt", "yuv420p", dst]
try:
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
except FileNotFoundError:
    sys.exit("ffmpeg was not found. Install it with:  winget install ffmpeg   (then reopen PowerShell)")

rng = np.random.default_rng(0)
n = 0
while n < max_frames:
    ok, f = cap.read()
    if not ok:
        break
    f = cv2.resize(f, (w, h), interpolation=cv2.INTER_AREA)
    out = f.astype(np.float32) * gain
    if sigma > 0:
        out += rng.normal(0, sigma, out.shape)                   # sensor noise after the light change
    proc.stdin.write(np.clip(out, 0, 255).astype(np.uint8).tobytes())
    n += 1
cap.release()
proc.stdin.close()
proc.wait()
print(f"Wrote {dst}: {n} frames at {fps:.2f} fps, {w}x{h}, level {level or 'default'}, "
      f"window {win_frac:.2f} of width x{win_gain}, rest x{rest_gain}, noise {sigma}")
