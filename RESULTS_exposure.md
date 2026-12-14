# Results log: exposure fix (backlight / direct sunlight)

Date: 2026-12-14   Author: Ayisha Rima   Project: CCTV Stream Diagnosis & Enhancement

All numbers below were measured by running the project's own scripts (`pipeline.py` with
`routing_exposure.yaml`) plus small measurement scripts that only read the clips and call the
module. Timings vary between runs. The backlit clips are stock clips made backlit by script
(`make_backlight_clip.py`: one fixed soft-edged bright rectangle on the left), not real
backlit footage. No company footage has been tested yet.

## Setup

Module: `modules/exposure.py` (score = near-white share, very-dark share, two-peak histogram;
fix = Mertens exposure fusion of a darker copy, the frame and a brighter copy, strengths from
slow running averages). Routing: `routing_exposure.yaml` (only `window_backlight` -> `exposure`
is implemented; noise, lighting and blur set to planned). Threshold 0.40, `BRIGHT_FULL` 0.15.

| Clip | Role | Scene | Backlight settings (window / rest) | Frames used |
|---|---|---|---|---|
| clip1 | tuning | garage, open door | x1.7 / x0.5 | 599 (20 s, 29.97 fps) |
| clip2 | tuning | office lobby, glass doors | x2.1 / x0.4 | 500 (20 s, 25 fps) |
| clip3 | **held-out final test** | workshop, NVR channel-list overlay | x1.7 / x0.5 | 599 (20 s, 29.97 fps) |
| clip4 | tuning | open-plan office, real windows | x2.1 / x0.4 | 1200 (20 s, 60 fps) |
| clip5 | tuning | hospital room, night-vision look | x2.5 / x0.3 | 482 (19.3 s, 25 fps) |

clip3 was chosen as the held-out clip before any scores were computed. It was not scored
until the threshold and constants were fixed.

## Experiment 1: does the score separate backlit from normal clips?

Every 15th frame of the first 20 s (same sampling as the pipeline), originals resized to 640 wide.

| Clip | Role | Original: mean score (max) | Original samples >= 0.40 | Backlit: mean score (min) | Backlit samples >= 0.40 | Backlit near-white share |
|---|---|---|---|---|---|---|
| clip1 | tuning | 0.203 (0.376) | 0% | 0.470 (0.206) | 82% | 0.073 |
| clip2 | tuning | 0.159 (0.196) | 0% | 0.894 (0.846) | 100% | 0.137 |
| clip4 | tuning | 0.057 (0.059) | 0% | 0.955 (0.948) | 100% | 0.182 |
| clip5 | tuning | 0.021 (0.022) | 0% | 0.981 (0.949) | 100% | 0.164 |
| clip3 | **held-out** | 0.000 (0.000) | 0% | **0.238 (0.196)** | **0% (FAIL)** | 0.039 |

- Threshold 0.40 is the lowest value that flags none of the tuning originals (clip1's real
  garage door reaches 0.376).
- **Held-out test failed:** clip3 backlit is never flagged. Only 3.9% of its pixels are
  near-white, and the score multiplies everything by `near-white share / 0.15`, so a mildly
  blown-out window cannot reach 0.40 however dark the rest is. clip1 (also mild, x1.7) is
  borderline for the same reason.

What-if for the `BRIGHT_FULL` constant (tuning clips only; **not applied**, the module still
uses 0.15):

| BRIGHT_FULL | clip1 backlit mean | clip1 backlit >= 0.40 | clip1 original >= 0.40 (false flags) | Other originals >= 0.40 |
|---|---|---|---|---|
| 0.15 (current) | 0.470 | 82% | 0% | 0% |
| 0.12 | 0.587 | 88% | 12% | 0% |
| 0.10 | 0.705 | 90% | 22% | 0% |

Loosening it flags clip1 backlit more often but starts flagging the real garage door in the
original clip1.

## Experiment 2: pipeline on the backlit clips

`python pipeline.py samples/clipN_backlit.mov <out> routing_exposure.yaml`, 640x360.

| Clip | Flagged | Score before to after | Fix applied (samples) | First applied | Skipped | Stability ratio | Ratio relative | ms/frame |
|---|---|---|---|---|---|---|---|---|
| clip1 | 80% | 0.464 to 0.460 | 31 / 40 | 4.5 s | 0 | 0.09 | 0.19 | 18.7 |
| clip2 | 100% | 0.894 to 0.026 | 33 / 34 | 0.6 s | 0 | 0.09 | 0.10 | 22.9 |
| clip3 (held-out) | 0% | 0.239 to 0.238 | 0 / 40 | never | 0 | 0.01 | 0.02 | 2.1 |
| clip4 | 100% | 0.955 to 0.012 | 79 / 80 | 0.25 s | 0 | 0.03 | 0.03 | 23.9 |
| clip5 | 100% | 0.981 to 0.032 | 32 / 33 | 0.6 s | 0 | 0.19 | 0.26 | 25.2 |

- No flicker: every stability ratio is far below the 1.2 target.
- About 17-23 ms/frame at 640x360 when the fix is on (whole pipeline, including decode and encode).
- **The "after" score overstates the fix.** On a clip4 frame the near-white share fell from
  0.182 to 0.000 only because blown-out pixels moved from 255 to about 232-240, just under
  the 240 cut (99th percentile 253 to 232). The window still looks flat white: detail that
  is already pure white cannot be recovered from a single frame. The real, visible gain is
  in the shadows (clip4 median brightness 52 to 71).
- **The score also understates the fix.** On a clip1 frame the shadows were clearly lifted
  (very-dark share 0.58 to 0.33, mean brightness 59 to 78, the person by the shelf becomes
  visible) but the near-white share stayed at 0.071, so the score did not move (0.465 to 0.466).
- Conclusion: this score measures *how blown out* the picture is, not *whether the fix helped*.

## Experiment 3: the first second (warm-up)

(a) Module alone, `observe` + `correct` on every frame. Darker-copy gain / brighter-copy gamma /
output mean brightness at frame 0, at 1 s, and settled (average of 5-15 s):

| Clip | Frame 0 | At 1 s | Settled | Largest frame-to-frame brightness step: first second / later |
|---|---|---|---|---|
| clip1 | 0.89 / 0.50 / 75.5 | 0.88 / 0.50 / 75.1 | 0.77 / 0.50 / 76.4 | 0.26 / 0.69 |
| clip2 | 0.60 / 0.50 / 100.8 | 0.60 / 0.50 / 100.6 | 0.59 / 0.50 / 101.5 | 0.26 / 0.48 |
| clip3 | 0.87 / 0.50 / 93.7 | 0.88 / 0.50 / 89.9 | 0.89 / 0.50 / 90.9 | 0.76 / 0.59 |
| clip4 | 0.55 / 0.58 / 105.1 | 0.55 / 0.57 / 105.6 | 0.55 / 0.57 / 105.6 | 0.10 / 0.36 |
| clip5 | 0.55 / 0.50 / 98.7 | 0.55 / 0.50 / 93.1 | 0.55 / 0.50 / 93.4 | 0.41 / 0.74 |

No over- or under-correction from the running averages: they start from the first frame's
values, output brightness is within about 5 grey levels of settled from frame 0, and steps in
the first second are no bigger than later. clip1's darker copy starts milder (0.89 vs 0.77),
a slight under-correction of the bright area that fades over several seconds.

(b) Pipeline output: mean brightness of corrected minus backlit input (grey levels):

| Clip | 0-0.5 s | 0.5-1 s | 1-1.5 s | 1.5-2 s | Settled 5-15 s |
|---|---|---|---|---|---|
| clip1 | -1.7 | -1.7 | -1.6 | -1.6 | 15.8 |
| clip2 | -1.8 | -0.2 | 5.5 | 10.0 | 9.8 |
| clip3 | -1.8 | -1.7 | -1.7 | -1.8 | -1.8 |
| clip4 | -1.5 | 1.5 | 4.9 | 5.5 | 5.3 |
| clip5 | -1.7 | 0.0 | 6.2 | 11.4 | 11.5 |

The pipeline **under-corrects for the first 1-1.5 s by design**: the fix only switches on after
two diagnosis samples above the threshold (frame 15) and then fades in over 1 s. No overshoot
was seen. The constant -1.7 is the re-encoding loss of the pipeline's mp4v writer (clip3, where
the fix never ran, shows it everywhere).

## Experiment 4: person detection: NOT RUN

`detect_compare.py` uses YOLO (`ultralytics`, which needs `torch`). On the test machine,
Windows Application Control blocks torch's DLLs (`shm.dll`, WinError 4551), so YOLO could not
run. A fallback with OpenCV's HOG person detector was not possible either: OpenCV 5.1 removed
`HOGDescriptor`. No detection numbers exist for this fix yet.

To run it on a machine where torch is allowed (about 2.3 GB RAM at most, for clip4):

```
python pipeline.py samples/clipN_backlit.mov out_expN routing_exposure.yaml
python detect_compare.py samples/clipN.mov samples/clipN_backlit.mov out_expN/corrected.mp4
```

The originals are 1920x1080 and longer than 20 s; `detect_compare.py` cuts all three to the
shortest, and frames line up because the backlit clips start at the original's frame 0.
In its output, "dark" = backlit and "fixed" = corrected.

## Conclusions (and their limits)

1. Exposure fusion runs without flicker (stability ratio 0.03-0.19) at about 20 ms/frame, and
   visibly lifts the dark side of a backlit picture.
2. It cannot restore an already blown-out window. It only tones it down slightly.
3. **The detector failed the held-out test** (clip3, 0% flagged) and is borderline on clip1:
   it depends too much on how many pixels are pure white. Mild backlight is missed.
4. **The score cannot judge the fix.** It can drop to near 0 when white pixels move just
   under the 240 cut, and stay flat when the shadows clearly improve. The pipeline's skip rule
   relies on this score, so it cannot tell a useful exposure fix from a useless one.
5. **Limits:** five stock clips, all made backlit by the same fixed rectangle on the left
   side, so the problem is unrealistically static. No real backlit or direct-sunlight footage,
   no company footage, and no detection test.

## Known problems found along the way

- `bright_share / 0.15` is too strict for mild backlight (clip3 held-out, clip1). Not changed
  yet: see the what-if table in Experiment 1.
- Installing `torch` on a machine where Application Control blocks it breaks test collection:
  `tests/test_project.py` only catches a missing torch, not one that fails to load
  (`OSError`). torch was uninstalled again for these runs.
- The 1-1.5 s pipeline warm-up means a backlit stream is shown uncorrected at the start.

## Next tests

- Run Experiment 4 (YOLO detection) where torch is allowed.
- Decide on `BRIGHT_FULL` (or a tile-based bright-area check) and re-test on a NEW held-out
  clip. clip3 has now been seen.
- An after-fix measure based on shadow detail (dark share, local contrast), not on white pixels.
- Real backlit footage with movement (doors opening, clouds), and direct sunlight.
