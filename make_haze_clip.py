"""Make a HAZY / FOGGY test clip with the standard haze model  I = J * t + A * (1 - t).

Usage:   python make_haze_clip.py samples/clip1.mov samples/clip1_haze_medium.mov --level medium
Levels:  clean  = no haze (same resize, length cap and encoding: use it as the reference)
         mild   = beta 0.6   (t about 0.55 at the top, 0.89 at the bottom)
         medium = beta 1.2   (t about 0.30 at the top, 0.79 at the bottom)
         heavy  = beta 2.0   (t about 0.14 at the top, 0.67 at the bottom)
Optional: python make_haze_clip.py in.mov out.mov 1.5   (beta; overrides the level)

J = the clean frame, A = the airlight (light grey, the colour of the fog),
t = exp(-beta * depth) = how much of the scene's own light gets through.
We have no depth map, so "depth" is faked by the image row: 0.2 at the bottom row (near)
up to 1.0 at the top row (far). That fits cameras looking across a room or street, not
cameras looking straight down. A fixed, very soft random variation (about 5%) makes the
fog less uniform. The fog does not move.
The output is 640 wide, keeps the source fps and is capped at 20 seconds.
Needs ffmpeg on the PATH. The clip is saved at high quality so the effect survives compression.
"""
import subprocess
import sys

import cv2
import numpy as np

LEVELS = {"clean": 0.0, "mild": 0.6, "medium": 1.2, "heavy": 2.0}
AIRLIGHT = np.array([228.0, 232.0, 232.0], np.float32)       # B, G, R: light grey, slightly cool
DEPTH_NEAR, DEPTH_FAR = 0.2, 1.0
VARIATION = 0.05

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
beta = float(args[2]) if len(args) > 2 else LEVELS[level or "medium"]
OUT_W, MAX_SECONDS = 640, 20

cap = cv2.VideoCapture(src)
if not cap.isOpened():
    sys.exit(f"Could not open {src}")
fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
src_w, src_h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
w = OUT_W
h = int(round(src_h * OUT_W / src_w / 2)) * 2                   # keep aspect, even height for yuv420p
max_frames = int(round(fps * MAX_SECONDS))

# One fixed transmission map t (h, w, 1).
depth = np.linspace(DEPTH_FAR, DEPTH_NEAR, h, dtype=np.float32)[:, None].repeat(w, axis=1)
rng = np.random.default_rng(0)
wobble = cv2.resize(rng.uniform(-1, 1, (5, 8)).astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC)
depth = depth * (1.0 + VARIATION * cv2.GaussianBlur(wobble, (0, 0), 0.05 * w))
t = np.exp(-beta * depth)[:, :, None]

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
    f = cv2.resize(f, (w, h), interpolation=cv2.INTER_AREA).astype(np.float32)
    out = f * t + AIRLIGHT * (1.0 - t)
    proc.stdin.write(np.clip(np.round(out), 0, 255).astype(np.uint8).tobytes())
    n += 1
cap.release()
proc.stdin.close()
proc.wait()
print(f"Wrote {dst}: {n} frames at {fps:.2f} fps, {w}x{h}, level {level or 'custom'}, beta {beta}, "
      f"t top {float(t[0].mean()):.2f} bottom {float(t[-1].mean()):.2f}")
