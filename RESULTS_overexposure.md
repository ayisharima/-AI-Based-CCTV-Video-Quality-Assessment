# Results log: overexposure / direct sunlight fix

Date: 2026-12-17   Author: Ayisha Rima   Project: CCTV Stream Diagnosis & Enhancement

**Read this first.** Overexposure was tested on **simulated clips only**. They were made by
`make_overexposed_clip.py`, which turns each pixel into linear light, multiplies it by 2^stops and
clips at 255. The main fix (`overexposure`) is **the inverse of that same curve**, so these
results are its **best case**. There is **no real overexposed footage** in the test set (none
was available), and **no clip has sky**. A normal sunny outdoor camera with a large white sky
has not been tested and may be flagged.

All numbers were measured with the project's own `pipeline.py` (lossless FFV1 output,
`--lossless`) plus small measurement scripts that only read the clips and call the modules.
The machine was busy during the batch, so the timings are rough (Experiment 6).

## Setup

Modules (all share the same diagnosis and the same slow running histogram; only the curve differs):

| Module | Fix |
|---|---|
| `overexposure` ("keep" in these experiments) | one tone curve on B, G, R: sRGB -> linear -> x 2^-s -> sRGB. s is chosen so the mean of the **unclipped** pixels (< 250) comes down to 110 (0 to 2.5 stops). Clipped pixels go to **240**, joined by a smooth shoulder from 200 |
| `overexposure_pull` ("pull") | the same, but clipped pixels follow the same curve as everything else (pulled down: white becomes grey) |
| `overexposure_gamma` | rival (a): `out = 255 x (in / 255) ^ gamma`, gamma >= 1 chosen so the mean of the whole picture comes down to 110 (gamma at most 4). White stays 255 |
| `overexposure_reinhard` | rival (b): Reinhard-style compression on LAB L only, `Y x (k + Y) / (1 + k Y)`, k <= 1 solved so the picture's mean comes down to 110. White stays white |

**Default changed after these experiments:** `overexposure` now uses "pull" (`clip_mode="pull"`), so
`overexposure` and `overexposure_pull` are the same. Every "keep" result below was measured with the
old default; to rerun it use `OverexposureModule(clip_mode="keep")` (`routing_overexposure_forced.yaml`
now runs pull).

Reinhard's textbook fixed key (0.18 / log-average) was tried first and **brightened** the dark
overexposed garage (clip1 hard, mean 125 -> 132), so its strength is solved for the same target
as the others. All three curves come from a running brightness histogram (0.95 old + 0.05 new
per frame, 160 wide) kept in `observe()`; `correct()` only reads it and applies a 256-entry
`cv2.LUT`.

Diagnosis (on the frame scaled to 320 wide):

```
white = share of grey >= 240          mean = mean grey (0-255)
score = min( ramp(white, 0.05 -> 0.20), ramp(mean, 105 -> 140) )      threshold 0.50
```

Contrast spread (P95 - P5) is **reported, not scored**: overexposure leaves it the same or raises
it on clip1, clip3 and clip5 (clip1: 0.87 clean -> 0.95 mild) and lowers it only on clip4, while
hazy clips have the lowest spread of all. The details also report `clipped_share` (any channel
>= 250) and `white_out_share` (all three >= 250), the part no fix can bring back.

Routing: `routing_overexposure.yaml` (noise order 1 and `direct_sunlight` -> `overexposure`
order 2 on; lighting, blur and fog planned). Forced runs (threshold 0):
`routing_overexposure_forced.yaml`, `routing_overexposure_pull_forced.yaml`,
`routing_overexposure_gamma_forced.yaml`, `routing_overexposure_reinhard_forced.yaml`.
Control: the same with `direct_sunlight` planned (noise only).

Clips: `make_overexposed_clip.py` at mild +0.8, medium +1.5, hard +2.2 stops, 640 wide, at most
20 s, crf 10. Reference for SSIM / PSNR = `clipN_haze_clean.mov` (the original with the same
resize, cap and encoding).

| Clip | Role | Scene |
|---|---|---|
| clip1 | tuning | garage, open door (dark scene) |
| clip2 | **held-out final test** | office lobby, glass, marble |
| clip3 | tuning | workshop, NVR overlay, bluish |
| clip4 | tuning | open-plan office, white walls |
| clip5 | tuning | hospital room, grey-blue |
| hazy clips 1-5 (mild / medium / heavy), backlit clips 1-5 (all levels), `clip new.mp4` (real backlit), `Clip haze.mp4` (real hazy, first 34 s) | false-alarm checks only | |

clip2 was chosen as the held-out clip before any overexposure score was computed: of the clips
not needed for tuning it is the brightest normal scene. (The *haze* score had once been computed
on clip2's overexposed clips, RESULTS_haze.md Experiment 2; none of the measures here had.)
No clip2 variant was used for tuning. No real overexposed clip was available, so the planned
real-clip test was not run.

## Experiment 1: does the score separate overexposed from normal clips?

Every 15th frame, raw score (no smoothing). Median (range). Flagged = share of samples >= 0.50.
The starting ramps were not changed: tuning could not catch the misses without moving the
near-white start (0.05) next to clean clip1 (up to 0.06).

| Clip / level | Near-white | Mean | Spread | Score | Flagged |
|---|---|---|---|---|---|
| clip1 clean / mild / medium / hard | 0.03 / 0.13 / 0.21 / 0.26 | 76 / 95 / 110 / 125 | 0.87 / 0.94 / 0.92 / 0.89 | 0.00 / 0.00 / 0.15 / 0.57 (0.39-0.71) | 0% / **0%** / **0%** / 75% |
| clip3 clean / mild / medium / hard | 0.00 / 0.07 / 0.16 / 0.23 | 98 / 123 / 144 / 165 | 0.70 / 0.79 / 0.77 / 0.71 | 0.00 / 0.14 / 0.72 / 1.00 | 0% / **0%** / 100% / 100% |
| clip4 clean / mild / medium / hard | 0.01 / 0.16 / 0.28 / 0.48 | 131 / 165 / 194 / 219 | 0.63 / 0.64 / 0.55 / 0.43 | 0.00 / 0.73 / 1.00 / 1.00 | 0% / 100% / 100% / 100% |
| clip5 clean / mild / medium / hard | 0.00 / 0.17 / 0.26 / 0.37 | 111 / 139 / 161 / 181 | 0.74 / 0.84 / 0.80 / 0.74 | 0.00 / 0.83 / 1.00 / 1.00 | 0% / 100% / 100% / 100% |
| **clip2 clean / mild / medium / hard (held out)** | 0.04 / 0.14 / 0.25 / 0.43 | 119 / 150 / 177 / 202 | 0.74 / 0.76 / 0.70 / 0.62 | 0.00 / **0.61 (0.52-0.66)** / 1.00 / 1.00 | 0% / 100% / 100% / 100% |

- **Held-out clip2 passed**: clean 0%, mild, medium and hard 100%. The mild margin is thin
  (lowest sample 0.52 against 0.50).
- **Expected misses: clip1 mild and medium.** clip1 is a dark garage with an open door; mildly
  overexposed it has a white door and a mean of 95-110, which is what a **backlit** picture looks
  like (backlit clips: mean 46-103). The score cannot tell them apart and is built to stay quiet
  on backlight. clip1 hard is caught on 75% of samples.
- **Also missed: clip3 mild** (only 7% near-white; the overexposure there lifts colours more than
  it whites things out).

## Experiment 2: false alarms (threshold 0.50, `routing_overexposure.yaml`)

| Clip | Flagged | Fix on | Max score |
|---|---|---|---|
| clean clips 1-5 (clip2 held out) | 0% | 0% | 0.00 |
| hazy clips 1-5, mild / medium / heavy | 0% | 0% | 0.00 |
| backlit clips 1-5, all levels | 0% | 0% | 0.00 |
| `clip new.mp4` (real backlit) | 0% | 0% | 0.00 |
| `Clip haze.mp4` (real hazy) | 0% | 0% | 0.00 |

No false alarm on any clip. Closest calls (from the raw measures): backlit clip4 mild has a mean
of 103 against a ramp start of 105 and 14% near-white; hazy clips never reach 5% near-white.

## Experiment 3: how much of each picture is clipped (no fix can help this part)

Mean over every 5th frame of the input. Any channel >= 250 / all three >= 250 (pure white).

| Clip | clean | mild | medium | hard |
|---|---|---|---|---|
| clip1 | 2.3% / 1.2% | 13.9% / 9.2% | 22.4% / 16.7% | 26.2% / 22.4% |
| clip2 (held out) | 3.7% / 0.7% | 14.0% / 9.6% | 23.6% / 18.8% | 40.2% / 32.1% |
| clip3 | 1.2% / 0.0% | 22.0% / 2.4% | 31.0% / 7.7% | 43.0% / 15.2% |
| clip4 | 0.5% / 0.0% | 15.4% / 10.7% | 26.6% / 19.8% | 51.3% / 35.8% |
| clip5 | 6.4% / 0.0% | 22.0% / 0.7% | 32.3% / 18.0% | 45.2% / 25.7% |

At the hard level a quarter to a half of the picture has lost at least one channel, and up to a
third is pure white. Whatever the fix does there, it cannot show what was in those pixels.

## Experiment 4: how close does each fix get to the clean clip?

Fix forced on (threshold 0). Every 5th frame. SSIM / PSNR (dB) against the clean clip. Control =
no fix (the overexposed clip). Auto = `routing_overexposure.yaml`; it switched the fix on for the
same samples as forced wherever the clip is flagged, so its numbers equal "keep" there and the
control elsewhere. Best per row in bold.

### Mild (+0.8 stops)

| Clip | Control | keep | pull | gamma | reinhard |
|---|---|---|---|---|---|
| clip1 | 0.903 / 20.2 | 0.903 / 20.2 | 0.903 / 20.2 | 0.903 / 20.2 | 0.903 / 20.2 |
| clip3 | 0.943 / 19.0 | 0.961 / 21.9 | 0.963 / **22.2** | **0.968** / 21.7 | 0.966 / 21.9 |
| clip4 | 0.940 / 17.2 | 0.963 / **24.9** | **0.973** / 23.1 | 0.848 / 17.7 | 0.891 / 19.7 |
| clip5 | 0.927 / 18.1 | 0.956 / 23.5 | **0.959 / 25.7** | 0.905 / 21.0 | 0.905 / 21.1 |
| **clip2 (held out)** | 0.923 / 17.9 | 0.950 / 25.5 | **0.960 / 26.3** | 0.875 / 20.5 | 0.876 / 20.5 |
| **Mean clips 1, 3, 4, 5** | 0.928 / 18.7 | 0.946 / 22.6 | **0.949 / 22.8** | 0.906 / 20.1 | 0.916 / 20.7 |

### Medium (+1.5 stops)

| Clip | Control | keep | pull | gamma | reinhard |
|---|---|---|---|---|---|
| clip1 | 0.761 / 15.6 | 0.761 / 15.6 | 0.761 / 15.6 | **0.770 / 15.7** | 0.768 / 15.7 |
| clip3 | 0.844 / 13.8 | 0.905 / 16.9 | **0.914 / 18.7** | 0.912 / 17.0 | 0.912 / 17.6 |
| clip4 | 0.831 / 11.8 | 0.853 / 17.4 | **0.930 / 19.5** | 0.668 / 14.4 | 0.814 / 15.4 |
| clip5 | 0.804 / 13.3 | 0.867 / 16.8 | **0.877 / 19.3** | 0.723 / 16.2 | 0.815 / 16.6 |
| **clip2 (held out)** | 0.806 / 12.4 | 0.857 / 17.5 | **0.907 / 20.6** | 0.653 / 15.4 | 0.807 / 16.1 |
| **Mean clips 1, 3, 4, 5** | 0.810 / 13.6 | 0.847 / 16.7 | **0.870 / 18.3** | 0.768 / 15.8 | 0.827 / 16.3 |

### Hard (+2.2 stops)

| Clip | Control | keep | pull | gamma | reinhard |
|---|---|---|---|---|---|
| clip1 | 0.625 / 12.9 | 0.625 / 12.9 | 0.625 / 12.9 | **0.747** / 14.3 | 0.742 / **14.4** |
| clip3 | 0.733 / 10.8 | 0.817 / 13.6 | **0.846 / 16.3** | 0.815 / 14.0 | 0.833 / 14.1 |
| clip4 | 0.685 / 8.9 | 0.681 / 12.1 | **0.816 / 17.0** | 0.619 / 12.1 | 0.671 / 10.5 |
| clip5 | 0.675 / 10.4 | 0.764 / 13.3 | **0.783 / 16.5** | 0.595 / 13.6 | 0.753 / 12.9 |
| **clip2 (held out)** | 0.673 / 9.3 | 0.724 / 12.7 | **0.819 / 17.3** | 0.575 / 12.7 | 0.693 / 11.4 |
| **Mean clips 1, 3, 4, 5** | 0.679 / 10.7 | 0.722 / 13.0 | **0.768 / 15.7** | 0.694 / 13.5 | 0.750 / 13.0 |

### Clean (fix forced on a clip with no overexposure: damage check)

| Clip | keep | pull | gamma | reinhard | Auto: fix on |
|---|---|---|---|---|---|
| clip1, clip3 | unchanged | unchanged | unchanged | 0.997-0.998 / 58-59 | 0% |
| clip4 (white walls) | 0.978 / 26.8 | 0.977 / 25.9 | 0.969 / 27.4 | 0.971 / 26.4 | 0% |
| clip5 | 0.999 / 55.3 | 0.999 / 57.4 | 0.999 / 57.7 | 0.998 / 58.1 | 0% |
| clip2 (held out) | 0.998 / 43.4 | 0.998 / 46.1 | 0.992 / 42.3 | 0.991 / 39.7 | 0% |

Forced on a normal picture the fixes do little (they only act above a mean of 110); the
brightest one, clip4, is darkened from 131 to 111-113. With the threshold the fix was never on
for a clean clip.

### Findings

- **"pull" is the closest to the clean clip at every level, on every flagged clip, including
  the held-out clip2** (hard: SSIM 0.819 vs 0.724 keep vs 0.673 no fix). Pulling the clipped
  white down with the rest restores the overall brightness balance of the original.
- **"keep" (clipped -> 240) helps less, and at hard on clip4 not at all** (0.681 vs 0.685): with
  half the picture clipped and held at 240, the rest has to be darkened hard to bring the
  unclipped mean to 110, and the steep shoulder (input 200-250 spread over about 125-240) adds a
  **colour cast** where one channel is clipped and the others are not (orange wood and carpet on
  clip4, cyan on clip3) and **amplifies noise** (see Experiment 5).
- **gamma** is worst on the bright scenes (clip4 medium 0.668, clip2 hard 0.575): to bring the
  mean to 110 with white fixed at 255 it needs gamma up to 4, which crushes mid-tones and makes
  the picture harsh and over-saturated.
- **reinhard** is gentle and never far from the control in either direction; white stays white,
  so it cannot darken much (clip4 hard mean 219 -> 199).
- **clip1: keep and pull do nothing.** Its unclipped pixels average about 87, already below the
  target of 110, so s = 0. Gamma and Reinhard, which aim at the mean of the *whole* picture, do
  help there (hard: 0.625 -> 0.747). Aiming at a fixed mean cannot know how bright the scene
  really was (clean clip1 has a mean of 76, clean clip4 131).
- **Best case:** the test clips were made by exactly the forward version of "pull"'s curve, so
  its lead over gamma and Reinhard is partly built in. A real camera has its own tone curve,
  auto-exposure and compression; a real overexposed clip may not invert this cleanly.
- **Why SSIM favours pulling down:** in the simulated clips the original still had real detail
  (walls, floor, window) where the simulation clipped it to white, at a darker value. Darkening
  the clipped area therefore moves it toward its true value, and the metric rewards it. On real
  overexposure the clipped area has no true value to move toward: pulling it down only turns
  white into flat grey. Part of pull's SSIM advantage would not carry over to real footage.

Before / after frames, hard level (clean / overexposed / keep / pull / gamma / reinhard):
`out/over/montage_clip1_hard.jpg`, `..._clip2_hard.jpg`, `..._clip3_hard.jpg`, `..._clip4_hard.jpg`.
By eye: **pull** has the right overall brightness but turns blown areas (window, sunlit floor)
into **flat grey patches** and looks dull; **keep** has strong colour casts; **gamma** is harsh;
**reinhard** is still washed out.

## Experiment 5: does the score fall only because pixels moved under the 240 cut? Skip rule and regressions

After-fix measures on the corrected video (every 5th frame, what the viewer gets). Near-white
share / mean grey / score. The score is `min(white term, mean term)`; the term that sets it is
named.

| Clip / level | Before | keep (clipped -> 240) | pull (clipped pulled down) |
|---|---|---|---|
| clip2 mild (held out) | 0.140 / 150 / 0.60 | 0.104 / 127 / 0.36 (white) | 0.006 / 121 / 0.02 (white) |
| clip3 medium | 0.158 / 144 / 0.72 | 0.086 / 128 / 0.24 (white) | 0.007 / 120 / 0.03 (white) |
| clip4 mild | 0.160 / 165 / 0.73 | 0.119 / 131 / 0.46 (white) | 0.003 / 120 / 0.02 (white) |
| clip5 mild | 0.175 / 140 / 0.83 | 0.023 / 124 / 0.04 (white) | 0.007 / 119 / 0.03 (white) |
| clip2 medium (held out) | 0.248 / 177 / 1.00 | 0.201 / 144 / 0.97 | 0.010 / 126 / 0.04 (white) |
| clip4 medium | 0.279 / 194 / 1.00 | 0.217 / 152 / **1.00** | 0.006 / 123 / 0.02 (white) |
| clip5 medium | 0.260 / 162 / 1.00 | 0.196 / 142 / 0.94 | 0.012 / 130 / 0.04 (white) |
| clip2 hard (held out) | 0.421 / 202 / 1.00 | 0.346 / 168 / **1.00** | 0.017 / 131 / 0.04 (white) |
| clip3 hard | 0.227 / 164 / 1.00 | 0.165 / 142 / 0.75 (white) | 0.008 / 125 / 0.03 (white) |
| clip4 hard | 0.479 / 219 / 1.00 | 0.385 / 182 / **1.00** | 0.010 / 125 / 0.02 (white) |
| clip5 hard | 0.373 / 182 / 1.00 | 0.280 / 158 / **1.00** | 0.017 / 134 / 0.04 (white) |

**Plainly: with "pull", the score falls only because the white pixels were moved under the
240 cut.** The near-white share drops to 0.3-1.7% on every clip, while the mean after the fix
(119-134) still gives a mean term of 0.39-0.74. The lost detail in those pixels is not back;
they are grey now instead of white. With **"keep"**, the clipped pixels stay at 240 and still
count, so its score falls only where enough unclipped near-white pixels were darkened; at
medium and hard it mostly stays at 0.94-1.00. **Neither "after" score is evidence of recovered
detail**; SSIM / PSNR (Experiment 4) are the honest measure. The dashboard should not show the
score drop as "fixed".

**Skip rule: it never rejected any fix.** 0 skipped samples for every fix (keep, pull, gamma,
reinhard, auto), every clip (1-5) and every level (clean, mild, medium, hard); per clip 33-80
samples, the fix on for all but the first. The rule only skips a fix whose own score rises by
more than 0.05; "keep" leaves the score at 1.00 on the hard clips (no rise), so it is kept even
though by its own score it did nothing.

**Regressions (another score worse by more than 0.15 after all fixes):** only the **grain**
score, and only on clip4: "keep" (and auto) on 79 of 80 samples at hard (grain 0.14 -> 0.33),
gamma on 79 of 80 at medium and hard (grain up to 0.45), gamma once on clip5 hard. The steep
parts of those curves (keep's shoulder about 2.3x, gamma 4 at the top about 4x) multiply the
noise and compression in the bright areas. **pull and reinhard: 0 regressions** (pull's curve
is never steeper than 1, its grain score falls).

## Experiment 6: speed

`ms_per_frame` from `report.json` (whole pipeline: decode, observe, diagnose, fix, lossless
write). **The machine was busy during this batch**: identical control runs at 640 wide took
12-34 ms. Quiet-machine timing was not repeated. Rough figures from the steadier runs:

| Size | Control | keep | pull | gamma | reinhard |
|---|---|---|---|---|---|
| 640x360 (mild clips 2-5) | 13.2-15.1 | 17.5-18.5 | 17.4-18.2 | 17.9-19.0 | 19.3-20.6 |
| 1920x1080 (`Clip haze.mp4`, fix forced, 2 repeats) | 66.6 / 67.5 | 79.6 / 83.8 | 79.7 / 80.5 | 79.8 / 80.4 | 90.1 / 89.2 |

keep, pull and gamma (one LUT per frame plus the running histogram) add about 4-5 ms per frame
at 640 wide and 13-16 ms at 1080p; reinhard, which also converts to LAB and back, adds about
6 ms and 23 ms.

## Experiment 7: flicker and the first second

Stability ratio (relative, log brightness; target 1.2 or lower), fix forced on, all clips and
levels: keep 0.01-0.25, pull 0.01-0.24, gamma 0.02-0.38, reinhard 0.01-0.33 (control
0.01-0.26). At 1080p on the real hazy clip (fix forced): keep / pull 0.52, gamma 0.70, reinhard
0.66 (control 0.47). All far below 1.2: the running histogram does not pulse.

First second: mean absolute difference from the clean clip (grey levels), seconds 0-1 /
from second 2. The fix fades in over 1 s after the second diagnosis sample, so the error falls
and never overshoots the control. Medium:

| Clip | Control | keep | pull | gamma | reinhard |
|---|---|---|---|---|---|
| clip2 (held out) | 57.3 / 55.8 | 54.3 / 23.0 | 53.1 / 17.1 | 51.6 / 36.3 | 54.0 / 28.1 |
| clip3 | 45.6 / 45.4 | 43.5 / 29.3 | 42.6 / 25.6 | 41.9 / 24.0 | 41.4 / 23.5 |
| clip4 | 61.5 / 61.6 | 49.4 / 20.1 | 43.8 / 12.3 | 43.7 / 43.3 | 52.2 / 33.0 |
| clip5 | 52.3 / 50.2 | 50.2 / 29.5 | 48.9 / 22.1 | 47.7 / 36.5 | 49.5 / 30.2 |

## Experiment 8: YOLO side check (hard level only, nothing tuned on it)

yolov8n, person class, conf 0.25, every 5th frame (`detect_compare.analyse`). Reference = the
clean clip. Frames with a person / caught (share of clean frames with a person where one is
still found) / extra (share of clean frames without a person where one is found) / mean
confidence.

| Clip | Clean | Control (hard) | keep | pull | gamma | reinhard |
|---|---|---|---|---|---|---|
| clip1 (120) | 100 / - / - / 0.61 | 100 / 100 / 0 / 0.77 | 100 / 100 / 0 / 0.77 | 100 / 100 / 0 / 0.77 | 100 / 100 / 0 / 0.77 | 100 / 100 / 0 / 0.77 |
| clip2 held out (100) | 20 / - / - / 0.61 | 25 / 95 / 8 / 0.59 | 24 / 95 / 6 / 0.58 | 22 / 95 / 4 / 0.56 | 23 / 90 / 6 / 0.56 | 22 / 95 / 4 / 0.59 |
| clip3 (120) | 66 / - / - / 0.62 | 48 / 70 / 5 / 0.57 | 45 / 66 / 5 / 0.56 | **55 / 80** / 7 / 0.58 | 48 / 70 / 5 / 0.64 | 46 / 67 / 5 / 0.63 |
| clip4 (240) | 100 / - / - / 0.47 | 100 / 100 / 0 / 0.51 | 100 / 100 / 0 / 0.53 | 100 / 100 / 0 / 0.57 | 100 / 100 / 0 / 0.51 | 100 / 100 / 0 / 0.52 |
| clip5 (97) | 97 / - / - / 0.67 | 99 / 100 / 67 / 0.62 | 99 / 100 / 67 / 0.62 | 98 / 99 / 67 / 0.62 | 96 / 97 / 67 / 0.58 | 99 / 100 / 67 / 0.61 |

- Overexposure costs detections only on **clip3** (person caught in 70% of the clean frames
  with a person). **pull** recovers part of it (80%); keep, gamma and reinhard do not (66-70%).
- On the other clips YOLO already finds the people in the overexposed clip, so there is nothing
  to recover; no fix loses a person there except gamma on clip2 (90%) and clip5 (97%).
- One clip with a measurable change is not proof of a detection benefit.

## Conclusions

1. **The diagnosis works on the simulated clips:** held-out clip2 flagged at all three levels,
   no false alarm on any clean, hazy or backlit clip, the real backlit clip or the real hazy
   clip. **Expected misses: clip1 mild and medium** (a dark scene with a white door looks like
   backlight) and clip3 mild. Thin margins: held-out clip2 mild (lowest 0.52) and backlit clip4
   mild (mean 103 against 105).
2. **Tested on simulated clips only**, made by the inverse of the main fix (best case). **No real
   overexposed footage, no sky.** A sunny outdoor scene with white sky may be flagged and darkened.
3. **Clipped white cannot be recovered.** At the hard level 26-51% of the picture has a clipped
   channel and 15-36% is pure white. The dashboard should say so and give the camera advice
   (Enable WDR; reposition camera), whatever the fix does.
4. **Pulling clipped pixels down ("pull") is closer to the original than keeping them at 240
   ("keep")** on every flagged clip and level, with no regressions, lower noise and the only
   YOLO gain (clip3). Its cost: blown areas become flat grey patches, and part of its lead is the
   best-case match to how the clips were made.
5. **"keep" was the default and was replaced by "pull"**: smaller gains, colour casts, and the
   grain score regresses on clip4 hard. `clip_mode` now defaults to "pull".
6. **The after-fix score is not evidence of a fix.** With pull it falls only because white
   pixels moved under the 240 cut; with keep it mostly does not fall at all. The skip rule never
   rejected a fix (0 samples anywhere), so it is no safety net here.
7. **Aiming at a fixed mean of 110 fails on dark scenes** (clip1: keep / pull do nothing) and
   over-darkens bright ones (clean clip4 131 -> 111 when forced).

## Not tested / next steps

- A real overexposed clip (none was available). Run the finished module on it **untuned**: score,
  before / after frames, clipped share.
- A scene with sky, and a real sunny outdoor camera (false-alarm check for the score).
- Quiet-machine timing (the batch ran on a busy machine).
- A fix for the flat grey patches of "pull" (for example a gentle lift of the clipped areas only,
  without a steep shoulder).
