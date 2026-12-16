"""Make an OVEREXPOSED test clip: the camera lets in too much light, bright areas clip to white.

Usage:   python make_overexposed_clip.py samples/clip1.mov samples/clip1_over_mild.mov --level mild
Levels:  mild   = +0.8 stops (x1.7 light)
         medium = +1.5 stops (x2.8 light)
         hard   = +2.2 stops (x4.6 light)
Optional: python make_overexposed_clip.py in.mov out.mov 1.2   (stops; overrides the level)

How: each pixel is turned back into linear light (sRGB curve, about ^2.2), multiplied by
2^stops like a longer exposure, turned back and clipped at 255. So dark areas brighten by
less than bright ones, and whatever passes 255 is lost, as in a real overexposed camera.
The output is 640 wide, keeps the source fps and is capped at 20 seconds.
Needs ffmpeg on the PATH. The clip is saved at high quality so the effect survives compression.
"""
import subprocess
import sys

import cv2
import numpy as np

LEVELS = {"mild": 0.8, "medium": 1.5, "hard": 2.2}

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
src, dst = args[0], args[1]
stops = float(args[2]) if len(args) > 2 else LEVELS[level or "medium"]
OUT_W, MAX_SECONDS = 640, 20

cap = cv2.VideoCapture(src)
if not cap.isOpened():
    sys.exit(f"Could not open {src}")
fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
src_w, src_h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
w = OUT_W
h = int(round(src_h * OUT_W / src_w / 2)) * 2                   # keep aspect, even height for yuv420p
max_frames = int(round(fps * MAX_SECONDS))

# One lookup table does the whole change: sRGB -> linear -> x 2^stops -> sRGB -> clip.
x = np.arange(256) / 255.0
lin = np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4) * 2.0 ** stops
srgb = np.where(lin <= 0.0031308, lin * 12.92, 1.055 * np.power(np.minimum(lin, 1.0), 1 / 2.4) - 0.055)
lut = np.clip(np.round(np.where(lin >= 1.0, 1.0, srgb) * 255), 0, 255).astype(np.uint8)

cmd = ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}",
       "-r", str(fps), "-i", "-", "-an", "-vcodec", "libx264", "-crf", "10", "-pix_fmt", "yuv420p", dst]
try:
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
except FileNotFoundError:
    sys.exit("ffmpeg was not found. Install it with:  winget install ffmpeg   (then reopen PowerShell)")

n = 0
while n < max_frames:
    ok, f = cap.read()
    if not ok:
        break
    f = cv2.resize(f, (w, h), interpolation=cv2.INTER_AREA)
    proc.stdin.write(cv2.LUT(f, lut).tobytes())
    n += 1
cap.release()
proc.stdin.close()
proc.wait()
print(f"Wrote {dst}: {n} frames at {fps:.2f} fps, {w}x{h}, level {level or 'custom'}, +{stops} stops")
