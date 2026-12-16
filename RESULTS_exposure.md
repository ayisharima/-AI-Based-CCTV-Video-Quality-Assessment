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

## Experiment 4: person detection

`detect_compare.py`, public model yolov8n, every 5th frame, after
`python pipeline.py samples/clipN_backlit.mov out/clipN routing_exposure.yaml`.
Original = the 1920x1080 source clip, cut to the same frames (the backlit clips start at its
frame 0). "Caught" and "extra" use the original as the answer key.

**Control row (re-encoded only):** the pipeline saves its output with the `mp4v` codec, which
itself loses quality. To separate that from the fix, each backlit clip was also run through the
pipeline with every fix switched off (same encoder, no correction). **Compare "corrected" with
"re-encoded only", not with "backlit".**

### Tuning clips (1, 2, 4, 5)

| Clip | Video | Frames with a person | Avg persons | Avg confidence | Caught vs original | Extra |
|---|---|---|---|---|---|---|
| clip1 (120 frames) | original | 100% | 1.25 | 0.71 | n/a | n/a |
| | backlit | 100% | 1.79 | 0.61 | 100% | 0% |
| | backlit, re-encoded only | 100% | 1.68 | 0.61 | 100% | 0% |
| | corrected | 100% | 1.63 | 0.61 | 100% | 0% |
| clip2 (100 frames) | original | 22% | 0.22 | 0.61 | n/a | n/a |
| | backlit | 19% | 0.21 | 0.58 | 86% | 0% |
| | backlit, re-encoded only | 17% | 0.19 | 0.57 | 77% | 0% |
| | corrected | 17% | 0.19 | 0.52 | 73% | 1% |
| clip4 (240 frames) | original | 100% | 4.47 | 0.46 | n/a | n/a |
| | backlit | 100% | 4.18 | 0.48 | 100% | 0% |
| | backlit, re-encoded only | 100% | 4.62 | 0.41 | 100% | 0% |
| | corrected | 100% | 4.03 | 0.45 | 100% | 0% |
| clip5 (97 frames) | original | 98% | 1.63 | 0.69 | n/a | n/a |
| | backlit | 97% | 1.53 | 0.62 | 99% | 0% |
| | backlit, re-encoded only | 97% | 1.54 | 0.58 | 99% | 0% |
| | corrected | 96% | 1.48 | 0.61 | 98% | 0% |

### Held-out clip (3)

| Clip | Video | Frames with a person | Avg persons | Avg confidence | Caught vs original | Extra |
|---|---|---|---|---|---|---|
| clip3 (120 frames) | original | 70% | 0.74 | 0.66 | n/a | n/a |
| | backlit | 68% | 0.71 | 0.66 | 94% | 6% |
| | backlit, re-encoded only | 62% | 0.68 | 0.61 | 86% | 8% |
| | corrected | 62% | 0.68 | 0.61 | 86% | 8% |

The fix never switched on for clip3 (0 of 40 samples flagged, see Experiment 2), so its
"corrected" video is identical in result to "re-encoded only". The whole drop from 94% to 86%
caught is caused by the pipeline's re-encoding, not by the fix.

### Findings

- **No detection benefit from the fix.** Against the re-encoded control, "caught" is equal on
  clips 1 and 4, one frame lower on clip5 (99% to 98%) and lower on clip2 (77% to 73%, which is
  one frame of 22 with a person; clip2 confidence also fell 0.57 to 0.52).
- Confidence went up with the fix on clip4 (0.41 to 0.45) and clip5 (0.58 to 0.61). Clip4 also
  has fewer boxes per frame (4.62 to 4.03, below the original's 4.47). "Caught" cannot show
  whether these were false boxes removed or real people lost.
- **The test was too easy, as in RESULTS.md Experiment 2:** the backlighting itself barely hurt
  YOLO on clips 1, 4 and 5 (99-100% caught), so there was little to recover. Only clip2
  (86% caught) and clip3 (94%) lost people, and the fix did not win them back on clip2.
- **The pipeline's re-encoding costs more than the fix gains:** 86% to 77% caught on clip2 and
  94% to 86% on clip3 from re-encoding alone. This affects every fix in the project, not only
  this one, and also applies to the earlier results in RESULTS.md.
- In clip1, the backlit and corrected versions show more boxes per frame (1.6-1.8) than the
  original (1.25): likely duplicate or false boxes in the darkened scene. "Extra" cannot show
  this, because the original has a person in every frame.
- Small samples: clip2 has only 22 frames with a person, so one frame is about 4-5 points.

## Experiment 5: person detection at three backlight levels, lossless output

Same detector and sampling as Experiment 4, but the pipeline now saves a **lossless** file
(`python pipeline.py ... --lossless`, FFV1 `.avi`), so the corrected video loses nothing to
re-encoding. Clips made with `python make_backlight_clip.py samples/clipN.mov
samples/clipN_backlit_LEVEL.mov --level LEVEL`:

| Level | Window | Rest | Noise sigma |
|---|---|---|---|
| mild | x1.7 | x0.5 | 0 |
| medium | x2.1 | x0.4 | 0 |
| hard | x2.5 | x0.15 | 4 |

Control = the backlit clip through the pipeline with every fix off, same lossless writer. In
every row it matched the backlit clip exactly, which confirms the writer adds no loss. All rows
of a clip were scored in one `analyse()` call, so they share one answer key (the original).
"Fix on" = diagnosis samples where the pipeline applied the exposure fix.
The original rows are the same at every level: clip1 100% / 1.25 / 0.71, clip2 22% / 0.22 /
0.61, clip3 70% / 0.74 / 0.66, clip4 100% / 4.47 / 0.46, clip5 98% / 1.63 / 0.69.

### Mild

| Clip | Video | Frames with a person | Avg persons | Avg confidence | Caught vs original | Extra |
|---|---|---|---|---|---|---|
| clip1 (fix on 31/40) | backlit = control | 100% | 1.79 | 0.61 | 100% | 0% |
| | corrected | 100% | 1.78 | 0.59 | 100% | 0% |
| clip2 (fix on 33/34) | backlit = control | 20% | 0.21 | 0.62 | 91% | 0% |
| | corrected | 19% | 0.20 | 0.64 | 86% | 0% |
| clip3 (fix on 0/40) | backlit = control | 68% | 0.71 | 0.66 | 94% | 6% |
| | corrected | 68% | 0.71 | 0.66 | 94% | 6% |
| clip4 (fix on 79/80) | backlit = control | 100% | 3.71 | 0.51 | 100% | 0% |
| | corrected | 100% | 3.73 | 0.52 | 100% | 0% |
| clip5 (fix on 32/33) | backlit = control | 97% | 1.58 | 0.65 | 99% | 0% |
| | corrected | 97% | 1.57 | 0.67 | 99% | 0% |

### Medium

| Clip | Video | Frames with a person | Avg persons | Avg confidence | Caught vs original | Extra |
|---|---|---|---|---|---|---|
| clip1 (fix on 33/40) | backlit = control | 100% | 1.81 | 0.60 | 100% | 0% |
| | corrected | 100% | 1.73 | 0.59 | 100% | 0% |
| clip2 (fix on 33/34) | backlit = control | 19% | 0.21 | 0.58 | 86% | 0% |
| | corrected | 19% | 0.21 | 0.57 | 86% | 0% |
| clip3 (fix on 39/40) | backlit = control | 71% | 0.74 | 0.64 | 94% | 17% |
| | corrected | 70% | 0.71 | 0.65 | 95% | 11% |
| clip4 (fix on 79/80) | backlit = control | 100% | 4.18 | 0.48 | 100% | 0% |
| | corrected | 100% | 3.97 | 0.49 | 100% | 0% |
| clip5 (fix on 32/33) | backlit = control | 97% | 1.51 | 0.65 | 99% | 0% |
| | corrected | 97% | 1.52 | 0.65 | 99% | 0% |

### Hard

| Clip | Video | Frames with a person | Avg persons | Avg confidence | Caught vs original | Extra |
|---|---|---|---|---|---|---|
| clip1 (fix on 33/40) | backlit = control | 82% | 0.88 | 0.67 | 82% | 0% |
| | corrected | 78% | 0.82 | 0.68 | 78% | 0% |
| clip2 (fix on 33/34) | backlit = control | 14% | 0.14 | 0.56 | 64% | 0% |
| | corrected | 16% | 0.17 | 0.52 | 73% | 0% |
| clip3 (fix on 39/40) | backlit = control | 32% | 0.39 | 0.44 | 43% | 8% |
| | corrected | 35% | 0.41 | 0.41 | 46% | 8% |
| clip4 (fix on 79/80) | backlit = control | 100% | 4.08 | 0.46 | 100% | 0% |
| | corrected | 100% | 4.13 | 0.50 | 100% | 0% |
| clip5 (fix on 32/33) | backlit = control | 96% | 1.37 | 0.57 | 98% | 0% |
| | corrected | 96% | 1.36 | 0.59 | 98% | 0% |

### Where people are lost, and whether the fix gets them back

Counted in frames. "Lost" = frames where the original found a person and the backlit clip did
not. "Fix" = corrected minus control (positive = recovered).

| Clip (frames with a person in original) | Mild: lost / fix | Medium: lost / fix | Hard: lost / fix |
|---|---|---|---|
| clip1 (120) | 0 / 0 | 0 / 0 | **22 / -4** |
| clip2 (22) | 2 / -1 | 3 / 0 | **8 / +2** |
| clip3 (84) | 5 / 0 (fix never on) | 5 / +1 | **48 / +3** |
| clip4 (240) | 0 / 0 | 0 / 0 | 0 / 0 |
| clip5 (95) | 1 / 0 | 1 / 0 | 2 / 0 |
| **Total** | **8 / -1** | **9 / +1** | **80 / +1** |

- **Mild and medium backlight barely hurt YOLO** (8-9 frames lost of 561), so there is almost
  nothing to recover.
- **Hard backlight does hurt** (80 frames lost: clip3 lost 48 of 84, clip1 22 of 120, clip2
  8 of 22), and **the fix does not recover them**: +2 on clip2 and +3 on clip3, but -4 on
  clip1, net +1 of 80.
- Clip4 never lost anyone, even at hard: people sit at a table away from the window, in a
  well-lit part of the original.
- Confidence changes with the fix are small and go both ways (-0.04 to +0.04).
- At medium, clip3's false alarms fell from 6 to 4 frames (of 36 without a person in the
  original); too few to call.
- The fix runs at medium and hard on clip3 (39/40), unlike Experiment 1's mild clip3, because
  the stronger window gain clips more pixels to white.
- Not tested: the hard level adds noise, and the noise fix was switched off in
  `routing_exposure.yaml`. Fusion brightens the noise along with the shadows, which may be
  why clip1 lost frames at hard.

## Experiment 6: how close is the corrected video to the original?

Backlit and corrected (lossless outputs from Experiment 5) compared with the original clip,
every 5th frame of the 20 s clips (97-240 frames per clip). The original is downscaled to
640x360 (INTER_AREA) to match. PSNR = `cv2.PSNR` on colour frames, as in
`compare_to_reference.py`. SSIM = Wang et al. (2004) on greyscale, 11x11 Gaussian window,
sigma 1.5 (own implementation: gives 1.0 for identical frames). Very dark = grey < 40,
near-white = grey > 240 (the exposure module's cuts). `compare_to_reference.py` was not used
directly: it has no SSIM or dark share, uses 250 for "blown", and upscales to the reference
size. The control is pixel-identical to backlit (lossless), so it is not listed.
o / b / c = original / backlit / corrected.

### Mild

| Clip | SSIM backlit to corrected | PSNR backlit to corrected | Mean brightness o / b / c | Very dark % o / b / c | Near-white % o / b / c |
|---|---|---|---|---|---|
| clip1 | 0.723 to 0.815 | 15.0 to 16.5 dB | 77 / 57 / 70 | 49.4 / 60.7 / 44.8 | 3.4 / 7.3 / 7.2 |
| clip2 | 0.742 to 0.806 | 13.4 to 14.7 dB | 121 / 92 / 97 | 2.4 / 22.3 / 10.7 | 4.2 / 11.3 / 0.7 |
| clip3 (fix never on) | 0.765 to 0.765 | 12.9 to 12.9 dB | 99 / 73 / 73 | 20.3 / 37.4 / 37.4 | 0.0 / 3.9 / 3.9 |
| clip4 | 0.733 to 0.733 | 12.2 to 12.6 dB | 133 / 103 / 98 | 2.5 / 9.4 / 8.7 | 1.5 / 14.0 / 0.5 |
| clip5 | 0.739 to 0.836 | 13.5 to 15.9 dB | 113 / 88 / 99 | 9.5 / 36.1 / 12.2 | 0.4 / 12.6 / 0.7 |

### Medium

| Clip | SSIM backlit to corrected | PSNR backlit to corrected | Mean brightness o / b / c | Very dark % o / b / c | Near-white % o / b / c |
|---|---|---|---|---|---|
| clip1 | 0.605 to 0.763 | 13.4 to 14.9 dB | 77 / 55 / 69 | 49.4 / 62.8 / 46.4 | 3.4 / 8.7 / 8.1 |
| clip2 | 0.626 to 0.763 | 11.7 to 13.8 dB | 121 / 89 / 100 | 2.4 / 35.4 / 10.0 | 4.2 / 13.7 / 0.8 |
| clip3 | 0.650 to 0.801 | 11.2 to 12.8 dB | 99 / 70 / 87 | 20.3 / 45.8 / 23.4 | 0.0 / 6.0 / 5.3 |
| clip4 | 0.608 to 0.716 | 10.7 to 12.7 dB | 133 / 98 / 105 | 2.5 / 26.7 / 4.3 | 1.5 / 18.2 / 0.7 |
| clip5 | 0.619 to 0.767 | 12.0 to 14.3 dB | 113 / 85 / 96 | 9.5 / 42.4 / 17.9 | 0.4 / 14.8 / 0.9 |

### Hard

| Clip | SSIM backlit to corrected | PSNR backlit to corrected | Mean brightness o / b / c | Very dark % o / b / c | Near-white % o / b / c |
|---|---|---|---|---|---|
| clip1 | 0.346 to 0.461 | 10.7 to 11.9 dB | 77 / 45 / 58 | 49.4 / 77.7 / 58.0 | 3.4 / 9.4 / 9.4 |
| clip2 | 0.325 to 0.464 | 9.1 to 10.8 dB | 121 / 73 / 86 | 2.4 / 65.2 / 39.7 | 4.2 / 15.5 / 1.2 |
| clip3 | 0.356 to 0.497 | 8.5 to 10.1 dB | 99 / 56 / 73 | 20.3 / 70.6 / 42.4 | 0.0 / 7.3 / 6.8 |
| clip4 | 0.320 to 0.474 | 8.3 to 10.2 dB | 133 / 79 / 92 | 2.5 / 64.5 / 27.9 | 1.5 / 19.7 / 0.9 |
| clip5 | 0.324 to 0.462 | 9.3 to 11.2 dB | 113 / 69 / 82 | 9.5 / 68.1 / 43.3 | 0.4 / 15.8 / 1.6 |

### Findings

- Wherever the fix ran, SSIM and PSNR moved toward the original (SSIM up to +0.16, PSNR up
  to +2.4 dB). Mild clip4 is flat (SSIM 0.733 both): toning the window down cancels the
  lifted shadows.
- Brightness recovers roughly a third to two-thirds of what the backlight removed and never
  overshoots the original: no over-correction.
- At hard the corrected clips stay far from the original: SSIM under 0.5, PSNR 10-12 dB, and
  the very-dark share is still 28-58% against 2.5-49% in the originals.
- Near-white falls below the original on clips 2, 4 and 5 (0.5-1.6%): the window is pulled
  just under 240, not restored (see Experiment 2).

### Caveats

- **PSNR has a ceiling here, and 20 dB is not reachable.** The fake window clips its area to
  pure white in the backlit clip, so that detail is gone. No fix can rebuild it, and that
  whole area keeps counting as error against the original.
- **SSIM and PSNR reward any brightening.** The backlit clips are darker than the original
  almost everywhere, so any method that brightens will score higher, whether or not it does
  anything useful about the backlight. These numbers only mean something next to rival fixes
  (see Experiment 7).
- **Mild clip3 got no fix because the detector missed it** (score below the 0.40 threshold,
  Experiment 1), not because the fix failed. Its "corrected" row is the untouched backlit clip.

## Experiment 7: three backlight fixes compared

Candidates, all FORCED ON (threshold 0.0) so the detector cannot decide for them:
(a) exposure fusion, `modules/exposure.py` (`routing_exposure_forced.yaml`);
(b) plain gamma toward mean brightness 110, `modules/exposure_gamma.py` (`routing_exposure_gamma.yaml`);
(c) CLAHE on the LAB L channel, smoothed over time, `modules/exposure_clahe.py` (`routing_exposure_clahe.yaml`).
(b) and (c) use the exposure module's own score, so only the fix differs. All keep their state
in slow running averages (0.95 / 0.05, as in lighting.py). (c) keeps CLAHE's effect as a
smoothed gain map on a 160x90 grid, because plain per-frame CLAHE pulsed in an earlier stress test.

`python pipeline.py samples/clipN_backlit_LEVEL.mov out/lossless/LEVEL/clipN_K routing_exposure_K.yaml --lossless`,
then the Experiment 6 measurements (SSIM, PSNR, very dark < 40) against the original.
ms/frame and stability come from the pipeline report (whole pipeline, including decode and
encode; target for stability ratio: 1.2 or lower). "Fix applied (skipped)" = diagnosis samples
where the fix was on; the first sample is always off (hysteresis), and the pipeline's skip
rule can still reject a fix that raises its own score by more than 0.05.

### Mild

| Clip | Candidate | SSIM | PSNR (dB) | Very dark % | ms/frame | Stability ratio / relative | Fix applied (skipped) |
|---|---|---|---|---|---|---|---|
| clip1 | backlit (no fix) | 0.723 | 15.0 | 60.7 | n/a | n/a | n/a |
|  | (a) fusion | 0.838 | 16.8 | 39.7 | 43.2 | 0.11 / 0.19 | 38/40 (1) |
|  | (b) gamma | 0.797 | 17.0 | 27.1 | 17.2 | 0.10 / 0.14 | 39/40 (0) |
|  | (c) CLAHE | 0.848 | 16.5 | 52.1 | 20.2 | 0.09 / 0.18 | 36/40 (3) |
| clip2 | backlit (no fix) | 0.742 | 13.4 | 22.3 | n/a | n/a | n/a |
|  | (a) fusion | 0.806 | 14.7 | 10.7 | 41.0 | 0.11 / 0.13 | 33/34 (0) |
|  | (b) gamma | 0.820 | 14.8 | 10.0 | 15.0 | 0.07 / 0.08 | 33/34 (0) |
|  | (c) CLAHE | 0.846 | 15.8 | 12.7 | 20.3 | 0.08 / 0.09 | 33/34 (0) |
| clip3 | backlit (no fix) | 0.765 | 12.9 | 37.4 | n/a | n/a | n/a |
|  | (a) fusion | 0.869 | 14.6 | 17.4 | 42.7 | 0.03 / 0.03 | 39/40 (0) |
|  | (b) gamma | 0.882 | 15.0 | 12.2 | 17.6 | 0.02 / 0.02 | 39/40 (0) |
|  | (c) CLAHE | 0.874 | 15.3 | 27.4 | 21.6 | 0.03 / 0.03 | 39/40 (0) |
| clip4 | backlit (no fix) | 0.733 | 12.2 | 9.4 | n/a | n/a | n/a |
|  | (a) fusion | 0.733 | 12.6 | 8.7 | 39.6 | 0.02 / 0.02 | 79/80 (0) |
|  | (b) gamma | 0.766 | 12.7 | 5.1 | 14.7 | 0.02 / 0.02 | 79/80 (0) |
|  | (c) CLAHE | 0.833 | 14.0 | 5.6 | 19.9 | 0.02 / 0.02 | 79/80 (0) |
| clip5 | backlit (no fix) | 0.739 | 13.5 | 36.1 | n/a | n/a | n/a |
|  | (a) fusion | 0.836 | 15.9 | 12.2 | 40.4 | 0.25 / 0.28 | 32/33 (0) |
|  | (b) gamma | 0.836 | 15.4 | 19.3 | 14.9 | 0.20 / 0.25 | 32/33 (0) |
|  | (c) CLAHE | 0.835 | 15.1 | 25.7 | 20.5 | 0.26 / 0.31 | 32/33 (0) |
| **mean** | backlit (no fix) | 0.740 | 13.4 | 33.2 | n/a | | |
| **mean** | (a) fusion | 0.816 | 14.9 | 17.7 | 41.4 | | |
| **mean** | (b) gamma | 0.820 | 15.0 | 14.7 | 15.9 | | |
| **mean** | (c) CLAHE | 0.847 | 15.3 | 24.7 | 20.5 | | |

### Medium

| Clip | Candidate | SSIM | PSNR (dB) | Very dark % | ms/frame | Stability ratio / relative | Fix applied (skipped) |
|---|---|---|---|---|---|---|---|
| clip1 | backlit (no fix) | 0.605 | 13.4 | 62.8 | n/a | n/a | n/a |
|  | (a) fusion | 0.791 | 15.1 | 42.5 | 41.8 | 0.10 / 0.18 | 39/40 (0) |
|  | (b) gamma | 0.773 | 15.4 | 28.9 | 16.7 | 0.10 / 0.15 | 39/40 (0) |
|  | (c) CLAHE | 0.785 | 15.0 | 52.9 | 20.2 | 0.08 / 0.18 | 39/40 (0) |
| clip2 | backlit (no fix) | 0.626 | 11.7 | 35.4 | n/a | n/a | n/a |
|  | (a) fusion | 0.763 | 13.8 | 10.0 | 40.7 | 0.09 / 0.10 | 33/34 (0) |
|  | (b) gamma | 0.737 | 12.9 | 14.5 | 15.0 | 0.06 / 0.08 | 33/34 (0) |
|  | (c) CLAHE | 0.766 | 13.7 | 17.9 | 20.1 | 0.08 / 0.08 | 33/34 (0) |
| clip3 | backlit (no fix) | 0.650 | 11.2 | 45.8 | n/a | n/a | n/a |
|  | (a) fusion | 0.801 | 12.8 | 23.4 | 41.9 | 0.03 / 0.04 | 39/40 (0) |
|  | (b) gamma | 0.823 | 13.1 | 16.7 | 17.2 | 0.02 / 0.02 | 39/40 (0) |
|  | (c) CLAHE | 0.794 | 13.2 | 31.4 | 21.2 | 0.03 / 0.03 | 39/40 (0) |
| clip4 | backlit (no fix) | 0.608 | 10.7 | 26.7 | n/a | n/a | n/a |
|  | (a) fusion | 0.716 | 12.7 | 4.3 | 39.8 | 0.03 / 0.03 | 79/80 (0) |
|  | (b) gamma | 0.670 | 11.4 | 10.4 | 14.2 | 0.02 / 0.02 | 79/80 (0) |
|  | (c) CLAHE | 0.739 | 12.3 | 9.9 | 21.3 | 0.02 / 0.02 | 79/80 (0) |
| clip5 | backlit (no fix) | 0.619 | 12.0 | 42.4 | n/a | n/a | n/a |
|  | (a) fusion | 0.767 | 14.3 | 17.9 | 41.7 | 0.22 / 0.27 | 32/33 (0) |
|  | (b) gamma | 0.756 | 13.6 | 24.5 | 15.9 | 0.19 / 0.25 | 32/33 (0) |
|  | (c) CLAHE | 0.750 | 13.5 | 30.8 | 20.6 | 0.24 / 0.33 | 32/33 (0) |
| **mean** | backlit (no fix) | 0.622 | 11.8 | 42.6 | n/a | | |
| **mean** | (a) fusion | 0.768 | 13.7 | 19.6 | 41.2 | | |
| **mean** | (b) gamma | 0.752 | 13.3 | 19.0 | 15.8 | | |
| **mean** | (c) CLAHE | 0.767 | 13.5 | 28.6 | 20.7 | | |

### Hard

| Clip | Candidate | SSIM | PSNR (dB) | Very dark % | ms/frame | Stability ratio / relative | Fix applied (skipped) |
|---|---|---|---|---|---|---|---|
| clip1 | backlit (no fix) | 0.346 | 10.7 | 77.7 | n/a | n/a | n/a |
|  | (a) fusion | 0.468 | 12.0 | 56.7 | 42.6 | 0.21 / 0.53 | 35/40 (4) |
|  | (b) gamma | 0.464 | 12.4 | 45.6 | 19.7 | 0.31 / 0.61 | 35/40 (4) |
|  | (c) CLAHE | 0.419 | 11.5 | 68.1 | 20.9 | 0.19 / 0.64 | 35/40 (4) |
| clip2 | backlit (no fix) | 0.325 | 9.1 | 65.2 | n/a | n/a | n/a |
|  | (a) fusion | 0.464 | 10.8 | 39.7 | 45.7 | 0.17 / 0.25 | 33/34 (0) |
|  | (b) gamma | 0.458 | 10.3 | 44.8 | 18.0 | 0.14 / 0.23 | 33/34 (0) |
|  | (c) CLAHE | 0.408 | 10.1 | 56.9 | 22.1 | 0.15 / 0.28 | 33/34 (0) |
| clip3 | backlit (no fix) | 0.356 | 8.5 | 70.6 | n/a | n/a | n/a |
|  | (a) fusion | 0.497 | 10.1 | 42.4 | 47.6 | 0.18 / 0.26 | 39/40 (0) |
|  | (b) gamma **not applied** | 0.356 | 8.5 | 70.6 | 16.1 | 0.11 / 0.28 | 0/40 (39) |
|  | (c) CLAHE | 0.446 | 9.5 | 54.8 | 22.8 | 0.18 / 0.32 | 39/40 (0) |
| clip4 | backlit (no fix) | 0.320 | 8.3 | 64.5 | n/a | n/a | n/a |
|  | (a) fusion | 0.474 | 10.2 | 27.9 | 41.4 | 0.14 / 0.19 | 79/80 (0) |
|  | (b) gamma | 0.434 | 9.4 | 50.6 | 17.5 | 0.15 / 0.20 | 79/80 (0) |
|  | (c) CLAHE | 0.404 | 9.2 | 55.3 | 19.7 | 0.14 / 0.22 | 79/80 (0) |
| clip5 | backlit (no fix) | 0.324 | 9.3 | 68.1 | n/a | n/a | n/a |
|  | (a) fusion | 0.462 | 11.2 | 43.3 | 42.0 | 0.23 / 0.39 | 32/33 (0) |
|  | (b) gamma | 0.462 | 10.8 | 44.3 | 18.7 | 0.19 / 0.36 | 32/33 (0) |
|  | (c) CLAHE | 0.410 | 10.3 | 57.9 | 21.9 | 0.19 / 0.44 | 32/33 (0) |
| **mean (clips 1,2,4,5)** | backlit (no fix) | 0.328 | 9.3 | 68.9 | n/a | | |
| **mean (clips 1,2,4,5)** | (a) fusion | 0.467 | 11.1 | 41.9 | 42.9 | | |
| **mean (clips 1,2,4,5)** | (b) gamma | 0.454 | 10.7 | 46.3 | 18.5 | | |
| **mean (clips 1,2,4,5)** | (c) CLAHE | 0.410 | 10.3 | 59.6 | 21.1 | | |

### Findings

- **(b) gamma never ran on hard clip3** (0/40 samples, 39 skipped): brightening raises the
  near-white share, which raises the shared exposure score by more than 0.05, so the skip rule
  rejected it. Its row is the untouched backlit clip, and hard means use clips 1, 2, 4 and 5.
  Hard clip1 lost 4 samples to the skip rule for all three candidates. "Forced on" is therefore
  not complete for those rows.
- **Mild: no clear winner.** (c) CLAHE has the best mean SSIM (0.847) and PSNR (15.3 dB),
  (b) gamma the lowest very-dark share (14.7%); (a) fusion is level with gamma on SSIM/PSNR.
- **Medium: (a) and (c) tie** on SSIM (0.768 vs 0.767); (a) has the best PSNR (13.7 dB).
- **Hard: (a) fusion is best on all three measures** (like for like, clips 1, 2, 4, 5:
  SSIM 0.467 vs 0.454 gamma and 0.410 CLAHE; PSNR 11.1 vs 10.7 and 10.3 dB; very dark 41.9% vs
  46.3% and 59.6%). The margin over gamma is small.
- **Forced on, (a) fixes mild clip3** (SSIM 0.765 to 0.869, PSNR 12.9 to 14.6 dB, very dark
  37.4% to 17.4%). In Experiment 6 it did nothing there only because its detector missed the clip.
- **Speed:** (b) gamma is fastest (about 16-19 ms/frame), (c) CLAHE about 20-21, (a) fusion
  about 41-43, so fusion is roughly 2-2.5x slower. In Experiment 2 fusion measured 19-25 ms/frame
  on the same machine, so absolute timings vary between sessions; compare within this table only.
- **No flicker from any candidate:** every stability ratio is 0.31 or lower (relative 0.64 or lower).
- The Experiment 6 caveats apply: these measures reward brightening, and the clipped window
  caps PSNR. A candidate scoring higher here is not shown to help detection; that was not
  tested for (b) and (c).

## Experiment 8: a REAL backlit clip

`samples/clip new.mp4`: 720x1280 portrait, 24 fps, 240 frames (10 s). Real sunlight through a
window straight into the lens; a person walks in (first detected at frame 5) and stands as a
near-black silhouette against the window. Stock-style footage, not a fixed CCTV camera. There is
no "normal" version of this clip, so SSIM/PSNR cannot be measured; detection and the pictures
are the test. All four outputs lossless (`--lossless`), forced on as in Experiment 7.

**Diagnosis on the raw clip** (every 15th frame): near-white (> 240) share only 1.3% (the sun is
a small spot), very-dark (< 40) share 79%.

| Score | Mean | Flagged |
|---|---|---|
| current `exposure.py` score (threshold 0.40) | 0.06 | **0%** |
| proposed two-region score (not applied; threshold 0.50) | 0.43 | 38% |

**Fixes, YOLO yolov8n on every frame:**

| Candidate | Frames with a person (after first detection) | Avg best confidence | Fix applied (skipped) | ms/frame | Stability ratio |
|---|---|---|---|---|---|
| control (no fix) | 89.4% | 0.74 | n/a | 33.2 | 0.18 |
| (a) fusion | 90.2% | 0.72 | 15/16 (0) | 163.0 | 0.55 |
| (b) gamma | 86.8% | 0.70 | 15/16 (0) | 47.0 | 0.87 |
| (c) CLAHE | 81.7% | 0.71 | 12/16 (3) | 61.6 | 0.58 |

**Inside the person's box (frame 150), median grey level:** control 46, fusion 77, gamma 128,
CLAHE 62. In the source, 14% of the person's pixels are at or below 10 and 30% at or below 20.
Seen side by side, every fix only turns the black silhouette into grey haze: no face, clothing
or other detail appears, and the lens flare spreads over the body.

### Findings

- **The current detector misses real backlight completely** (0% flagged). It was tuned on the
  synthetic clips, where a large window is clipped to white. Here the bright area is small and
  the dark area is huge. The proposed two-region score does better (38%) but is still weak.
  Thresholds tuned on synthetic clips do not carry over to real footage.
- **No fix helps detection.** YOLO already finds the silhouette by its shape (89% of frames
  without any fix). Fusion +0.8 points, gamma -2.6, CLAHE -7.7.
- **The person's detail cannot be recovered in software.** The camera exposed for the window,
  so the person was recorded as near-black. Brightening shows grey, not detail.
- Fusion took 163 ms/frame on this 720x1280 clip (about 6 frames per second), too slow for
  real-time use at this resolution.
- One real clip only, 10 s. Not CCTV footage.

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
   and no company footage. The detector is the small public YOLO model, not the company's.
6. **Person detection did not improve** (Experiment 4): equal or slightly worse than the
   re-encoded control on every clip. The pipeline's `mp4v` re-encoding lost more detections
   than the fix changed.
7. **With lossless output and harder backlight (Experiment 5) the result holds:** hard
   backlight loses 80 frames with a person, and the fix recovers a net 1 of them.
8. **Against simple rivals (Experiment 7), fusion is only clearly ahead at hard backlight**,
   by a small margin over plain gamma, and it is the slowest of the three.
9. **On a real backlit clip (Experiment 8) no software fix recovers the person.** The detail
   was never recorded. Backlight is a camera problem (WDR / backlight compensation, camera
   position, fill light). Software can detect it and warn, not repair it.

## Known problems found along the way

- `bright_share / 0.15` is too strict for mild backlight (clip3 held-out, clip1). Not changed
  yet: see the what-if table in Experiment 1.
- Installing `torch` on a machine where Application Control blocks it breaks test collection:
  `tests/test_project.py` only catches a missing torch, not one that fails to load
  (`OSError`). torch was uninstalled for Experiments 1-3; later the block was gone, torch
  2.15.0 loaded normally and Experiment 4 was run with it.
- The pipeline writes `corrected.mp4` with the `mp4v` codec, which by itself lowers YOLO
  detection (Experiment 4 control rows). `pipeline.py --lossless` (FFV1 `.avi`) now avoids
  this for tests; the default stays mp4 so the dashboard can still play it.
- The 1-1.5 s pipeline warm-up means a backlit stream is shown uncorrected at the start.

## Next tests

- Hard level with the noise fix switched on before the exposure fix (noise order 1, exposure 2).
- Decide on `BRIGHT_FULL` (or a tile-based bright-area check) and re-test on a NEW held-out
  clip. clip3 has now been seen.
- An after-fix measure based on shadow detail (dark share, local contrast), not on white pixels.
- Real backlit footage with movement (doors opening, clouds), and direct sunlight.
