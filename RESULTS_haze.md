# Results log: haze / fog fix

Date: 2026-12-16   Author: Ayisha Rima   Project: CCTV Stream Diagnosis & Enhancement

All numbers below were measured by running the project's own `pipeline.py` (lossless FFV1
output, `--lossless`) plus small measurement scripts that only read the clips and call the
modules. Timings vary between runs on this machine (see Experiment 4). The hazy clips in
Experiments 1-5 are stock clips made hazy by script (`make_haze_clip.py`), not real fog.
Experiment 6 uses one real hazy CCTV clip, of which only the first 34 s could be decoded.
No company footage has been tested yet.

## Setup

Modules (all share the same diagnosis, so only the fix differs):

| Module | Fix |
|---|---|
| `haze` | dark channel prior dehazing (He et al.): airlight A from the brightest 0.1% of the dark channel, transmission t = 1 - 0.85 x dark channel(I / A), a "tolerance" guard that leaves pixels close to A (sky, white walls) almost alone, fast guided filter with the current frame as guide, t >= 0.25 (Experiments 1-10; see Experiment 11 for the current defaults). A and the rough transmission are slow running averages (observe). Estimation at 320 / 640 wide, recovery at full size. |
| `haze_clahe` | rival: CLAHE on the L channel of LAB, effect smoothed over time (as `exposure_clahe`) |
| `haze_stretch` | rival: plain contrast stretch, each colour channel from its 1st to its 99th percentile, the two points smoothed over time |

Diagnosis: `score = min(ramp(dark channel mean), ramp(contrast spread P95-P5), ramp(mean saturation))`,
all measured on the frame scaled to 320 wide. All three must agree. Threshold 0.50.
**Experiments 1-6 use this three-term version.** A fourth term (black level) was added
afterwards, in Experiment 8; the module now uses four terms.

| Ramp | Starting values | Tuned values (clips 1-4) |
|---|---|---|
| dark channel mean: 0 at / 1 at | 0.35 / 0.60 | 0.37 / 0.48 |
| contrast spread: 0 at / 1 at (lower = hazier) | 0.60 / 0.30 | 0.62 / 0.52 |
| saturation: 0 at / 1 at (lower = hazier) | 0.25 / 0.10 | 0.40 / 0.22 |

Routing: `routing_haze.yaml` (noise order 1 and fog -> `haze` order 2 on; lighting and blur
planned). Comparison runs: `routing_haze_forced.yaml`, `routing_haze_clahe_forced.yaml`,
`routing_haze_stretch_forced.yaml` (threshold 0.0, fix always on). Control: the same routing
with fog set to planned (same writer, no haze fix).

Fake haze (`make_haze_clip.py`): `I = J x t + A x (1 - t)`, A = light grey, t = exp(-beta x depth),
depth faked by the image row (0.2 at the bottom, 1.0 at the top), with a fixed soft 5% variation.
The **clean** level goes through the same resize (640 wide), 20 s cap and encoding, and is the
reference for SSIM and PSNR.

| Level | beta | t at top / bottom |
|---|---|---|
| clean | 0 | 1.00 / 1.00 |
| mild | 0.6 | 0.55 / 0.89 |
| medium | 1.2 | 0.30 / 0.79 |
| heavy | 2.0 | 0.14 / 0.67 |

| Clip | Role | Scene | Frames used |
|---|---|---|---|
| clip1 | tuning | garage, open door | 599 (20 s, 29.97 fps) |
| clip2 | tuning | office lobby, glass, marble | 500 (20 s, 25 fps) |
| clip3 | tuning | workshop, NVR overlay, bluish | 599 (20 s, 29.97 fps) |
| clip4 | tuning | open-plan office, **white walls** | 1200 (20 s, 60 fps) |
| clip5 | **held-out final test** | hospital room, grey-blue, night-vision look | 482 (19.3 s, 25 fps) |
| clip new | false-alarm check only | real backlit clip, dark | 240 (10 s, 24 fps) |
| Clip haze | real hazy clip (Experiment 6) | warehouse, grey veil over everything, 1920x1080 | 510 of 6943 (34 s, 15 fps): the file is cut off |

clip5 was chosen as the held-out clip before any score was computed, because its low colour
makes it the hardest false-alarm case for a score that uses low saturation. The ramps were
fixed before clip5 was scored, and not changed afterwards. The real `Clip haze.mp4` arrived
after the tuning was done, so it was not used for tuning either.

## Experiment 1: does the score separate hazy from clean clips?

Every 15th frame. Median (range). Flagged = share of samples with score >= 0.50.

| Clip / level | Dark channel | Contrast spread | Saturation | Score (start) | Flagged (start) | Score (tuned) | Flagged (tuned) |
|---|---|---|---|---|---|---|---|
| clip1 / clean | 0.17 (0.15-0.19) | 0.87 (0.84-0.92) | 0.28 (0.27-0.30) | 0.00 | 0% | 0.00 | 0% |
| clip1 / mild | 0.39 (0.37-0.40) | 0.67 (0.63-0.69) | 0.08 (0.08-0.09) | 0.00 | 0% | 0.00 | **0%** |
| clip1 / medium | 0.53 (0.52-0.54) | 0.56 (0.53-0.58) | 0.05 (0.05-0.06) | 0.12 | 0% | 0.55 | 75% |
| clip1 / heavy | 0.66 (0.64-0.66) | 0.45 (0.43-0.46) | 0.04 (0.04-0.04) | 0.50 | 35% | 1.00 | 100% |
| clip2 / clean | 0.33 (0.31-0.35) | 0.74 (0.72-0.76) | 0.13 (0.12-0.14) | 0.00 | 0% | 0.00 | 0% |
| clip2 / mild | 0.49 (0.48-0.50) | 0.56 (0.55-0.57) | 0.07 (0.07-0.07) | 0.13 | 0% | 0.59 | 88% |
| clip2 / medium | 0.60 (0.59-0.60) | 0.45 (0.45-0.47) | 0.05 (0.05-0.05) | 0.48 | 6% | 1.00 | 100% |
| clip2 / heavy | 0.69 (0.68-0.70) | 0.36 (0.35-0.36) | 0.04 (0.03-0.04) | 0.81 | 100% | 1.00 | 100% |
| clip3 / clean | 0.13 (0.13-0.14) | 0.70 (0.70-0.74) | 0.64 (0.63-0.65) | 0.00 | 0% | 0.00 | 0% |
| clip3 / mild | 0.35 (0.35-0.36) | 0.59 (0.58-0.62) | 0.35 (0.34-0.36) | 0.00 | 0% | 0.00 | **0%** |
| clip3 / medium | 0.50 (0.50-0.51) | 0.51 (0.50-0.53) | 0.22 (0.22-0.23) | 0.22 | 0% | 1.00 | 100% |
| clip3 / heavy | 0.63 (0.63-0.64) | 0.41 (0.41-0.44) | 0.13 (0.13-0.13) | 0.63 | 100% | 1.00 | 100% |
| clip4 / clean | 0.35 (0.34-0.35) | 0.63 (0.62-0.64) | 0.18 (0.18-0.19) | 0.00 | 0% | 0.00 | 0% |
| clip4 / mild | 0.51 (0.51-0.51) | 0.46 (0.45-0.46) | 0.10 (0.10-0.10) | 0.47 | 0% | 1.00 | 100% |
| clip4 / medium | 0.62 (0.61-0.62) | 0.37 (0.37-0.37) | 0.06 (0.06-0.07) | 0.77 | 100% | 1.00 | 100% |
| clip4 / heavy | 0.71 (0.71-0.71) | 0.29 (0.28-0.29) | 0.04 (0.04-0.04) | 1.00 | 100% | 1.00 | 100% |
| clip new (clean) | 0.05 (0.01-0.07) | 0.32 (0.17-0.54) | 0.57 (0.52-0.72) | 0.00 | 0% | 0.00 | 0% |
| **clip5 / clean (held out)** | 0.26 (0.25-0.28) | 0.74 (0.73-0.78) | 0.39 (0.37-0.40) | 0.00 | 0% | 0.00 | 0% |
| **clip5 / mild (held out)** | 0.44 (0.44-0.46) | 0.59 (0.58-0.62) | 0.20 (0.19-0.20) | 0.03 | 0% | 0.28 | **0%** |
| **clip5 / medium (held out)** | 0.57 (0.56-0.58) | 0.48 (0.48-0.51) | 0.12 (0.12-0.12) | 0.39 | 0% | 1.00 | 100% |
| **clip5 / heavy (held out)** | 0.67 (0.67-0.68) | 0.38 (0.38-0.42) | 0.07 (0.07-0.07) | 0.72 | 100% | 1.00 | 100% |
| **Clip haze (real)** | 0.49 (0.46-0.50) | 0.33 (0.33-0.35) | 0.05 (0.04-0.06) | 0.55 | **91%** | 1.00 | 100% |

### Findings

- **The starting ramps were too strict**: they missed most medium haze (clip1, clip3: 0%). They
  did flag the real clip (91%) before any tuning.
- **Tuned ramps, tuning clips:** clean 0% on every clip, medium and heavy 75-100%. Mild is
  caught on 2 of 4 (clip2, clip4) and missed on clip1 and clip3.
- **Held-out clip5:** clean 0%, medium and heavy 100%, mild 0%. The same pattern as the tuning
  clips: the held-out test passed for clean / medium / heavy.
- **Real clip:** 100% flagged with the tuned ramps.
- **Thin margin on white walls:** clean clip4's dark channel peaks at 0.35 against a ramp start
  of 0.37, and its spread is 0.62-0.64 against 0.62. A slightly paler white-wall scene could be
  flagged.
- **Saturation depends on the scene:** colourful clip3 under medium haze (0.22) is still more
  saturated than clean clip2 (0.13). The saturation ramp had to be loose (0.40 -> 0.22), so it
  mostly rules out colourful scenes; the dark channel and spread do most of the work.

## Experiment 2: false alarms (threshold 0.50, `routing_haze.yaml`)

| Clip | Flagged | Fix on | Max score |
|---|---|---|---|
| clean clips 1-5 (clip5 held out) | 0% | 0% | 0.00 |
| clip new (real, dark) | 0% | 0% | 0.00 |
| overexposed clips 1, 2, 3, 5, all three levels | 0% | 0% | 0.19 (clip2 hard), else 0.00 |
| overexposed clip4, mild | 0% | 0% | 0.00 |
| **overexposed clip4, medium** | **100%** | **99%** | 0.81 |
| **overexposed clip4, hard** | **100%** | **99%** | 1.00 |

**Failure:** an overexposed white-walled room (clip4 at +1.5 and +2.2 stops: up to 44% of the
picture clipped to white, little colour, squeezed contrast) looks like fog to this score, and
the dehazing fix is switched on. This is the "frame filled by a pale surface" case predicted in
the plan: with these three measures, it cannot be told apart from fog. What the fix does to such
a picture was not measured.

## Experiment 3: how close does each fix get to the clean clip?

Fix forced on (threshold 0) for all three candidates. Every 5th frame. SSIM / PSNR (dB) against
the clean clip. Control = no fix, same writer (identical to the hazy clip). "Auto: fix on" =
share of samples where `routing_haze.yaml` (threshold 0.50) switched `haze` on by itself.

### Clean (fix forced on a clip with no haze: damage check)

| Clip | Control | haze (DCP) | haze_clahe | haze_stretch | Auto: fix on |
|---|---|---|---|---|---|
| clip1 | 1.000 / lossless | 0.906 / 30.0 | 0.863 / 28.7 | 0.989 / 53.0 | 0% |
| clip2 | 1.000 / lossless | 0.855 / 26.7 | 0.945 / 32.5 | 0.916 / 33.0 | 0% |
| clip3 | 1.000 / lossless | 0.982 / 34.0 | 0.952 / 30.8 | 0.903 / 30.7 | 0% |
| clip4 | 1.000 / lossless | 0.872 / 19.7 | 0.966 / 28.7 | 0.984 / 35.1 | 0% |
| **clip5 (held out)** | 1.000 / lossless | 0.881 / 29.7 | 0.961 / 33.4 | 0.972 / 32.7 | 0% |
| **Mean clips 1-4** | 1.000 | 0.904 / 27.6 | 0.931 / 30.2 | 0.948 / 38.0 | |

### Mild

| Clip | Hazy (= control) | haze (DCP) | haze_clahe | haze_stretch | Auto: fix on |
|---|---|---|---|---|---|
| clip1 | 0.649 / 13.0 | **0.850 / 20.8** | 0.641 / 13.2 | 0.740 / 16.7 | 0% |
| clip2 | 0.901 / 17.1 | 0.898 / 18.0 | 0.900 / 18.9 | **0.932 / 22.8** | 97% |
| clip3 | 0.841 / 15.6 | **0.972 / 26.9** | 0.855 / 17.9 | 0.910 / 17.7 | 0% |
| clip4 | 0.916 / 17.3 | 0.909 / 17.3 | 0.915 / 19.9 | **0.948 / 22.3** | 99% |
| **clip5 (held out)** | 0.860 / 16.4 | **0.924 / 21.2** | 0.857 / 17.3 | 0.911 / 18.2 | 0% |
| **Mean clips 1-4** | 0.826 / 15.7 | **0.907 / 20.7** | 0.828 / 17.5 | 0.883 / 19.9 | |

### Medium

| Clip | Hazy (= control) | haze (DCP) | haze_clahe | haze_stretch | Auto: fix on |
|---|---|---|---|---|---|
| clip1 | 0.530 / 8.7 | **0.750 / 18.0** | 0.541 / 9.7 | 0.638 / 11.2 | 98% |
| clip2 | 0.788 / 12.6 | **0.920 / 20.7** | 0.819 / 14.9 | 0.889 / 17.3 | 97% |
| clip3 | 0.696 / 11.2 | **0.931 / 21.1** | 0.731 / 13.7 | 0.824 / 13.5 | 98% |
| clip4 | 0.814 / 12.9 | **0.929 / 19.6** | 0.829 / 15.3 | 0.904 / 18.3 | 99% |
| **clip5 (held out)** | 0.735 / 12.0 | **0.915 / 21.9** | 0.749 / 13.5 | 0.842 / 14.4 | 97% |
| **Mean clips 1-4** | 0.707 / 11.4 | **0.882 / 19.9** | 0.730 / 13.4 | 0.814 / 15.1 | |

### Heavy

| Clip | Hazy (= control) | haze (DCP) | haze_clahe | haze_stretch | Auto: fix on |
|---|---|---|---|---|---|
| clip1 | 0.433 / 6.4 | **0.652 / 13.2** | 0.452 / 7.3 | 0.554 / 8.0 | 98% |
| clip2 | 0.672 / 10.0 | **0.866 / 16.9** | 0.713 / 11.6 | 0.807 / 13.2 | 97% |
| clip3 | 0.563 / 8.6 | **0.804 / 13.9** | 0.604 / 10.5 | 0.713 / 10.4 | 98% |
| clip4 | 0.700 / 10.4 | **0.899 / 18.3** | 0.720 / 12.1 | 0.847 / 14.7 | 99% |
| **clip5 (held out)** | 0.616 / 9.4 | **0.808 / 15.0** | 0.637 / 10.8 | 0.751 / 11.4 | 97% |
| **Mean clips 1-4** | 0.592 / 8.9 | **0.805 / 15.6** | 0.622 / 10.4 | 0.730 / 11.6 | |

Haze measures before -> after, medium level (dark channel / spread / saturation; clean values
in Experiment 1):

| Clip | Hazy | haze (DCP) | haze_stretch |
|---|---|---|---|
| clip1 | 0.53 / 0.56 / 0.05 | 0.23 / 0.77 / 0.16 | 0.40 / 0.82 / 0.10 |
| clip2 | 0.60 / 0.46 / 0.05 | 0.29 / 0.73 / 0.16 | 0.43 / 0.80 / 0.10 |
| clip3 | 0.50 / 0.51 / 0.22 | 0.23 / 0.70 / 0.45 | 0.39 / 0.85 / 0.23 |
| clip4 | 0.62 / 0.37 / 0.06 | 0.28 / 0.67 / 0.20 | 0.36 / 0.77 / 0.19 |
| clip5 (held out) | 0.57 / 0.49 / 0.12 | 0.31 / 0.75 / 0.23 | 0.45 / 0.86 / 0.11 |

### Findings

- **Dark channel dehazing wins clearly at medium and heavy haze**, on every clip including the
  held-out one: mean SSIM 0.882 vs 0.814 (stretch) vs 0.730 (CLAHE) at medium, 0.805 vs 0.730
  vs 0.622 at heavy. It is the only fix that brings the dark channel and saturation back near
  the clean values; the stretch raises the contrast spread to 0.77-0.86, above the clean value on
  4 of 5 clips, while leaving much of the veil (dark channel 0.36-0.45).
- **CLAHE barely helps** (+0.02 to +0.04 SSIM over doing nothing). It stretches local contrast
  but does not remove the grey veil.
- **At mild haze the result is mixed.** DCP is best on clip1, clip3 and clip5, but on the two
  bright scenes (clip2, clip4) it is slightly worse than doing nothing (0.898 vs 0.901, 0.909
  vs 0.916), and the plain stretch is best. **Those two are exactly the mild clips where the
  auto run switches the fix on**; on the mild clips where DCP would help most, the score does
  not flag them.
- **On a clean picture, DCP does the most damage** (mean SSIM 0.904; clip4's white walls drop
  to 19.7 dB). The diagnosis is the safety gate: with threshold 0.50 the fix was never switched
  on for a clean clip.
- **Caveat:** PSNR and SSIM here measure distance to the clean clip made with the same haze
  model the dark channel method assumes (`I = J t + A (1 - t)`). That is the best case for DCP.
  Real fog, a dirty dome or smoke do not follow the model exactly.

## Experiment 4: speed

`ms_per_frame` from `report.json` = the whole pipeline (decode, all modules' observe, diagnose,
fix, lossless write). This machine's timings are noisy: the first runs of the batch were 2-3x
slower than later identical runs (for example 637 ms/frame once for clean clip3 with DCP).
The numbers below are the medium and heavy runs (640x360), which were stable, and two repeats
on the real clip (1920x1080).

| Clip size | Control (no fix) | haze (DCP) | haze_clahe | haze_stretch |
|---|---|---|---|---|
| 640x360 (medium + heavy runs) | 11-13 | 31-33 | 17-19 | 16-18 |
| 1920x1080 real clip, repeat 1 | 51.7 | 116.0 | 92.1 | 81.0 |
| 1920x1080 real clip, repeat 2 | 51.9 | 117.1 | 91.5 | 78.3 |

The DCP fix adds about 20 ms per frame at 640 wide and about 65 ms per frame at 1080p
(module alone: about 20 ms observe + 78 ms correct at 1080p when timed in isolation, before
pipeline overlap). The stretch adds about 6 ms (640) / 28 ms (1080p). A first version of the
module took 96 ms per 1080p frame; the speed-ups were cv2 channel minimums, a two-pass
full-size recovery (`I x s - A x (s - 1)`) and the fast guided filter (He & Sun 2015).

## Experiment 5: flicker and the first second

Stability ratio (relative, log brightness; target 1.2 or lower), fix forced on:

| Level | haze (DCP) | haze_clahe | haze_stretch |
|---|---|---|---|
| clean | 0.02-0.42 | 0.02-0.25 | 0.02-0.28 |
| mild | 0.03-0.41 | 0.01-0.16 | 0.02-0.28 |
| medium | 0.03-0.36 | 0.01-0.12 | 0.02-0.25 |
| heavy | 0.02-0.29 | 0.01-0.09 | 0.02-0.20 |

The highest value is always clip5 (held out). All are far below 1.2.

First second (mean absolute difference from the clean clip, grey levels): the fix fades in over
the first second, so the error falls steadily and never overshoots. Example, medium:

| Clip | Control, s 0-1 / from s 2 | haze (DCP), s 0-1 / from s 2 |
|---|---|---|
| clip1 | 80.6 / 80.8 | 72.7 / 24.4 |
| clip2 | 53.0 / 53.8 | 47.2 / 17.7 |
| clip3 | 59.3 / 60.9 | 53.4 / 15.9 |
| clip4 | 49.8 / 49.8 | 33.0 / 20.3 |
| clip5 (held out) | 52.5 / 53.4 | 47.9 / 15.5 |

The same holds for heavy (DCP 98.8 -> 42.3 on clip1, no step above the control in any clip).

## Experiment 6: a REAL hazy clip (`samples/Clip haze.mp4`)

A warehouse camera with a grey veil over the whole picture. The veil looks the same near and
far, so it is more likely a dirty or fogged dome (or smoke / dust) than fog with depth. The
file is incomplete: its header says 6943 frames (7.7 minutes at 15 fps) but only the first 510
frames (34 s) can be decoded ("partial file"). Everything here uses those 510 frames.
There is no clean version, so there is no SSIM or PSNR. Every 5th frame:

| | Dark channel | Contrast spread | Saturation | Mean brightness | RMS contrast | Fog score after fix |
|---|---|---|---|---|---|---|
| Original | 0.485 | 0.334 | 0.047 | 139.5 | 0.101 | (0.98 before) |
| Control (no fix) | 0.485 | 0.334 | 0.047 | 139.5 | 0.101 | |
| haze (DCP) | **0.238** | 0.520 | **0.203** | 90.7 | 0.158 | 0.03 |
| haze_clahe | 0.453 | 0.335 | 0.049 | 134.4 | 0.108 | 0.74 |
| haze_stretch | 0.390 | **0.787** | 0.149 | 130.1 | **0.228** | 0.03 |

`routing_haze.yaml` (threshold 0.50) switched the haze fix on for 97% of samples by itself
(the first sample is always before the hysteresis allows it), same as forced.

Flicker. The pipeline's stability ratio was above the 1.2 target for two fixes, so each fix
was also run with its running averages FROZEN after 2 s (a frozen fix cannot pulse):

| | Pipeline ratio (plain / relative) | Relative, live | Relative, frozen |
|---|---|---|---|
| Control | 0.66 / 0.47 | | |
| haze (DCP) | 1.56 / 1.84 | 1.78 | 1.68 |
| haze_clahe | 0.65 / 0.48 | 0.47 | 0.47 |
| haze_stretch | 1.55 / 1.24 | 1.23 | 1.22 |

Live and frozen are nearly the same, so **the fixes do not pulse**. The ratio is above 1 because
both fixes multiply contrast (DCP up to 4x), and that also multiplies the small brightness
changes that are already in this camera's video (compression, the camera's own exposure). The
picture will look about 1.5x more "lively" than the original, not flicker because of the fix.

Speed: see Experiment 4 (1080p: control 52, DCP 116-117, CLAHE 92, stretch 78-81 ms/frame).

Before/after frames (original / control / DCP / CLAHE / stretch at frames 60, 255, 450):
`out/haze/real/montage.jpg`.

### Findings

- **DCP removes the veil** (dark channel 0.49 -> 0.24, saturation 0.05 -> 0.20): colours come
  back (a red shirt becomes clearly red), shadows get depth. It also darkens the picture
  (mean 139 -> 91) and makes the source's compression blocks more visible.
- **The stretch gives the most contrast** (spread 0.33 -> 0.79) but removes less of the veil
  and adds some colour noise.
- **CLAHE does almost nothing** here (fog score still 0.74 after the fix).
- Without a reference, "better" here is judged by eye and by the haze measures, which DCP is
  built to lower. It is not proof that the picture is closer to the truth.

## Experiment 7: what does the haze fix do to an overexposed picture?

Experiment 2's false alarm: overexposed clip4 (white walls) at +1.5 and +2.2 stops was flagged
as fog and the dehazing fix switched on. Here the fix is forced on and compared with the no-fix
control. Reference = `clip4_haze_clean.mov` (the original clip4 with the same resize, length
cap and encoding). Every 5th frame. The three-term auto run from Experiment 2 gives the same
numbers as forced, because it had the fix on for 99% of samples.

| Level | | SSIM | PSNR (dB) | Mean brightness | Clipped (>= 250) | Very dark (< 40) |
|---|---|---|---|---|---|---|
| (original clip4) | | 1 | - | 131 | 0.1% | 2.8% |
| medium (+1.5 stops) | control (no fix) | **0.831** | 11.8 | 194 | 25.4% | 1.6% |
| medium (+1.5 stops) | haze forced on | 0.762 | **13.9** | 169 | 25.9% | 3.6% |
| hard (+2.2 stops) | control (no fix) | **0.685** | 8.9 | 219 | 44.4% | 1.1% |
| hard (+2.2 stops) | haze forced on | 0.617 | **9.8** | 204 | 44.6% | 3.1% |

**It harms.** SSIM (structure) drops by 0.07 at both levels. PSNR rises by 1-2 dB only because
the fix darkens the whole picture toward the original's brightness. The clipped walls stay
white (nothing to recover there), the mid-tones get darker and an orange colour cast appears on
the carpet and walls. Frames: `out/haze/over/clip4_medium_montage.jpg` and
`clip4_hard_montage.jpg` (original / overexposed / haze fix).

## Experiment 8: black level as a fourth diagnosis term

Because Experiment 7 showed harm, the black level was added:
`score = min(ramp(dark channel), ramp(spread), ramp(saturation), ramp(black level))`, with
black level = 1st percentile of min(B, G, R) / 255 on the 320-wide frame, ramp 0 at **0.11**,
1 at **0.20**. The ramp was set from the tuning clips only (clips 1-4 and clip new): highest
clean value 0.102 (clip2), lowest mild value 0.122 (clip3). The overexposed clips were not
used to set it; they are the test.

**clip5 is no longer a held-out clip.** Its results were seen in Experiments 1-5 before this
term was designed, so below it is marked "seen". There is no unseen fake-haze clip left.

Black level per clip (median, every 15th frame):

| | clean | mild | medium | heavy |
|---|---|---|---|---|
| clip1 | 0.000 | 0.153 | 0.257 | 0.365 |
| clip2 | 0.094 | 0.243 | 0.349 | 0.455 |
| clip3 | 0.004 | 0.137 | 0.239 | 0.345 |
| clip4 | 0.039 | 0.290 | 0.425 | 0.529 |
| clip5 (seen) | 0.004 | 0.200 | 0.302 | 0.404 |
| clip new | 0.000 | | | |
| Clip haze (real) | | | 0.316 | |

| Overexposed | mild | medium | hard |
|---|---|---|---|
| clip1 | 0.004 | 0.016 | 0.035 |
| clip2 | 0.137 | 0.180 | 0.235 |
| clip3 | 0.008 | 0.020 | 0.035 |
| clip4 | 0.067 | 0.094 | 0.129 |
| clip5 | 0.004 | 0.008 | 0.016 |

Overexposure lifts dark pixels much less than fog does (fog adds airlight to every pixel;
overexposure multiplies, and dark x gain stays dark).

### Experiment 1 again, both versions (flagged = share of samples with score >= 0.50)

| Clip / level | 3 terms | 4 terms |
|---|---|---|
| clips 1-4 clean | 0% | 0% |
| clip1 / mild, medium, heavy | 0 / 75 / 100% | 0 / 75 / 100% |
| clip2 / mild, medium, heavy | 88 / 100 / 100% | 88 / 100 / 100% |
| clip3 / mild, medium, heavy | 0 / 100 / 100% | 0 / 100 / 100% |
| clip4 / mild, medium, heavy | 100 / 100 / 100% | 100 / 100 / 100% |
| clip new | 0% | 0% |
| clip5 (seen) / clean, mild, medium, heavy | 0 / 0 / 100 / 100% | 0 / 0 / 100 / 100% |
| Clip haze (real) | 100% | 100% |

Identical on every hazy and clean clip. A fourth term in a minimum can only lower the score,
so it cannot catch more mild haze; it can only remove false alarms.

### Experiment 2 again, both versions (pipeline, `routing_haze.yaml`, threshold 0.50)

| Clip | 3 terms: flagged / fix on / max score | 4 terms: flagged / fix on / max score |
|---|---|---|
| clean clips 1-5 | 0% / 0% / 0.00 | 0% / 0% / 0.00 |
| clip new | 0% / 0% / 0.00 | 0% / 0% / 0.00 |
| overexposed clips 1, 2, 3, 5 (all levels), clip4 mild | 0% / 0% / 0.19 at most | 0% / 0% / 0.19 at most |
| **overexposed clip4 medium** | **100% / 99% / 0.81** | **0% / 0% / 0.00** |
| **overexposed clip4 hard** | **100% / 99% / 1.00** | **0% / 0% / 0.30** |

The false alarm is gone. **The margin is thin**: overexposed clip4 hard has a black level of
0.118-0.137 against a ramp start of 0.11 (score up to 0.30); a slightly harder overexposure of a
white room would reach the threshold again. Overexposed clip2 hard has a black level of 0.235
(full black-level term) and is kept off only by the other three terms.

## Experiment 9: person detection (YOLO) on the real hazy clip

`detect_compare.py`'s `analyse()`, yolov8n, person class, confidence 0.25, every 5th frame
(102 frames). The original is the answer key, as in the exposure experiments.

| Video | Frames with a person | Avg persons | Avg confidence | Original's person frames caught | Extra frames |
|---|---|---|---|---|---|
| original | 12.7% | 0.14 | 0.623 | 100% | 0% |
| control (no fix) | 12.7% | 0.14 | 0.623 | 100% | 0% |
| haze (DCP) | 12.7% | 0.14 | 0.581 | 84.6% | 2.2% |
| haze_stretch | 11.8% | 0.14 | 0.534 | 92.3% | 0% |

Only 13 sampled frames have a person, and the first 4 are identical in all versions (the fix
switches on after the second diagnosis sample and fades in over 1 s), so about 7 frames really
test the fix. The 4 frames where the versions disagree, checked by eye:

| Frame | Original | haze (DCP) | haze_stretch |
|---|---|---|---|
| 35 | false box on the shelves (0.33); the real person is missed | nothing (person still missed) | nothing (person still missed) |
| 170 | person found (0.60) | **person missed** | person found (0.28) |
| 225 | nothing | **false box on the shelves (0.28)** | nothing |
| 255 | nothing | **false box on the shelves (0.25)** | nothing |

**Neither fix helps detection here; the haze fix makes it slightly worse** (one real person
lost, two false boxes added, confidence down from 0.62 to 0.58). The stretch keeps the people
but with lower confidence (0.53). The haze version also shows coloured fringes around the
moving person (frame 170). Small sample: one 34 s clip with one person walking.

## Experiment 10: updating the transmission every N frames

New setting `update_every` (module constant `UPDATE_EVERY`, default **1** = the behaviour of
Experiments 1-9; with N = 1 the output is identical to the committed version, 0 pixel
difference over 60 frames). With N > 1, `observe()` re-estimates A and the transmission only on
every N-th frame, with the running averages rescaled (0.95^N, 0.90^N) so they react over the
same time; the refined transmission and the two full-size recovery maps are computed once per
update and reused until the next one.

Speed, module alone (observe + correct), 60 frames of the real clip at 1920x1080, the five
settings interleaved over 4 rounds so a busy machine affects them all equally:

| N | ms per 1080p frame, median (min-max) |
|---|---|
| 1 | 89.3 (87.8-98.6) |
| 2 | 55.2 (52.9-58.0) |
| 5 | 30.2 (28.9-30.7) |
| 10 | 20.3 (19.5-20.7) |
| 15 | 17.1 (16.3-18.0) |

What is left at large N (about 13-17 ms) is the full-size multiply and subtract, which must run
on every frame. Full pipeline runs of the same clip were also made, but the machine was busy
during them (control 67 ms instead of 52; N = 2 slower than N = 1, which is impossible since it
does strictly less work), so those timings are not reported.

Quality (fix forced on, medium fake haze, SSIM against the clean clip from frame 60 on):

| N | clip1 (person walking) mean / lowest frame | clip4 (people seated) mean / lowest | Stability (relative) clip1 / clip4 / real |
|---|---|---|---|
| 1 | 0.7603 / 0.7438 | 0.9314 / 0.9295 | 0.09 / 0.03 / 1.84 |
| 2 | 0.7602 / 0.7432 | 0.9314 / 0.9294 | 0.09 / 0.03 / 1.77 |
| 5 | 0.7607 / 0.7449 | 0.9314 / 0.9294 | 0.10 / 0.03 / 1.63 |
| 10 | 0.7599 / 0.7383 | 0.9313 / 0.9295 | 0.10 / 0.03 / 1.70 |
| 15 | 0.7593 / 0.7370 | 0.9313 / 0.9294 | 0.10 / 0.03 / 1.67 |

(These clip1 numbers are a little higher than Experiment 3's 0.750 because frames 0-59, the
fade-in, are left out here; compare the rows with each other.)

Full pipeline on a quiet machine (nothing else running), real clip 1920x1080, fix forced on,
default H.264 output, three rounds with the runs interleaved:

| Round | Control (no fix) | N = 1 | N = 5 |
|---|---|---|---|
| 1 | 43.3 | 111.2 | 67.7 |
| 2 | 36.9 | 129.4 | 75.0 |
| 3 | 38.0 | 119.6 | 49.3 |
| **Median** | **38.0** | **119.6** | **67.7** |

N = 5 was faster than N = 1 in every round. The fix's own cost drops from about +82 to about
+30 ms per 1080p frame. Stability (relative) on the real clip: 1.84 (N = 1), 1.63 (N = 5).

**Up to N = 5 there is no measurable quality loss and the module is 3x faster** (89 -> 30 ms at
1080p). At N = 10-15 the worst frame with a walking person drops slightly (0.744 -> 0.737),
which fits a map that is up to 14 frames old around a moving person.

**The default is now `UPDATE_EVERY = 5`** (changed after the quiet-machine timing above).
Experiments 1-9 were run with N = 1.

## Experiment 11: less artifact amplification (strength, floor, colour smoothing)

On the real clip the corrected video showed heavy blocky colour noise and coloured smears
around moving people: the dehazing multiplies the source's compression artefacts by 1/t.
Three changes to `modules/haze.py`, each a parameter with a default:

| Parameter | Before | Now | What it does |
|---|---|---|---|
| `strength` | 1.0 | **0.8** | `out = input + strength x (dehazed - input)` (folded into the recovery maps, so the blend happens before clipping to 0-255; no extra cost) |
| `t_min` | 0.25 | **0.35** | transmission floor: amplification at most 2.9x instead of 4x |
| `chroma_sigma` | 0 | **2.5 px** | Gaussian on the a and b channels (LAB) of the result at full size; L (brightness) untouched |

With `strength=1.0, t_min=0.25, chroma_sigma=0` the output is identical to the previous
version (0 pixel difference over 40 frames). `update_every` stays 5.

Real clip (`Clip haze.mp4`, first 34 s, 1920x1080), fix forced on. Measures every 5th frame
from lossless runs. Colour noise = fine-grain energy of LAB a + b (|channel - Gaussian blur
sigma 2|), over the whole frame and on pixels that moved in the last 5 frames. Brightness
detail = the same on L. Smear = 99th percentile of colour strength in a crop around the
moving person at frame 170.

| | Dark channel | Saturation | Contrast spread | Colour noise, all | Colour noise, moving | Smear (f170) | Brightness detail | L RMS contrast |
|---|---|---|---|---|---|---|---|---|
| original | 0.485 | 0.047 | 0.334 | 0.449 | 0.647 | 26.2 | 1.124 | 25.7 |
| previous fix | 0.236 | 0.204 | 0.522 | 1.104 | 1.643 | 62.2 | 1.921 | 42.5 |
| **new fix** | 0.288 | 0.153 | 0.484 | **0.505** | **0.663** | 56.6 | 1.776 | 38.6 |

Speed and flicker: full pipeline, 1080p, default H.264 output, three interleaved rounds
(ms per frame; stability ratio plain / relative, the same in every round):

| | Round 1 | Round 2 | Round 3 | Median | Stability |
|---|---|---|---|---|---|
| control (no fix) | 28.0 | 37.1 | 33.6 | 33.6 | 0.66 / 0.47 |
| previous fix | 57.4 | 66.2 | 63.7 | 63.7 | 1.39 / 1.63 |
| **new fix** | 96.8 | 98.2 | 103.9 | **98.2** | **1.24 / 1.28** |

Full-resolution frames (original / previous / new): `out/haze/real/v3_f0060.jpg`,
`v3_f0255.jpg`, `v3_f0450.jpg`; person crop at frame 170: `v3_f0170_person_crop.jpg`.

### Findings

- **The fine colour noise is gone**: -54% over the whole frame and -60% on moving pixels,
  back to within 12% (all) and 2% (moving) of the original's own level.
- **The large coloured smears around moving people are only slightly reduced** (-9% at frame
  170): they are tens of pixels wide, far wider than a 2.5 px blur. They are still clearly
  visible beside the person's legs.
- **The blocky brightness pattern from compression is not reduced** by the colour smoothing
  (it is in L, which is kept sharp on purpose); the lower floor and strength make it a little
  less strong.
- **Clarity lost:** the new fix keeps about 79% of the previous fix's haze removal (dark
  channel), 68% of its saturation gain, 80% of its contrast gain and 82% of its brightness-
  detail gain (7.5% less fine detail than the previous fix). By eye: slightly lighter and a
  little less contrasty, colours a little paler, text overlays still sharp.
- **Flicker is lower** (relative stability 1.63 -> 1.28), still just above the 1.2 target on
  this clip (Experiment 6: the camera's own changes made more visible).
- **Cost:** +35 ms per 1080p frame over the previous fix (fix total about +65 ms over the
  control). Timed alone, the colour step is about 20 ms: LAB conversion both ways 7 ms,
  splitting and merging the channels 7 ms, the two blurs 6 ms. Not cheap.

## Conclusions (and their limits)

1. **On the real hazy clip, the haze fix is a visual-clarity enhancement, not a proven
   detection fix.** It clearly improved the haze measures (dark channel 0.49 -> 0.24,
   saturation 0.05 -> 0.20) and the look (veil removed, colours back), but it did NOT improve
   person detection with YOLO: one real person lost, two false boxes added, average confidence
   down from 0.62 to 0.58 (Experiment 9). That is a small sample (one 34 s clip, about 7 frames
   with a person that test the fix), so it does not prove the fix hurts detection either; it
   shows no benefit. The fix should be offered for people watching the video, not as a way to
   make the detector find more people.
2. **Dark channel dehazing is the best of the three fixes on fake haze**, by a clear margin at
   medium and heavy, including the held-out clip5. On the real clip it visibly removes the veil.
3. **Haze is (partly) software-solvable,** unlike backlight: the information is still in the
   picture, only mixed with grey. Where the fog is so thick that t is below 0.25, the fix
   stops (by design), and the far part of the picture stays foggy (clip1 heavy).
4. **The diagnosis works for clean / medium / heavy** (0% clean, 75-100% medium and heavy,
   held-out included; real clip 100%) but **misses mild haze on 3 of 5 clips**. The three-term
   version **flagged an overexposed white room as fog**, and the fix then harmed it (SSIM -0.07,
   Experiment 7). The black level term removes that false alarm without changing any other
   result, but with a thin margin (Experiment 8), and clip5 was no longer unseen when it was
   added.
5. **At mild haze on bright scenes, the fix that gets switched on is slightly worse than doing
   nothing**, and the plain stretch would have been better.
6. **No fix pulses** (stability 0.42 or lower on the fake clips; on the real clip the higher
   ratio is the camera's own small changes made more visible, as the frozen test shows).
7. **Cost:** about +20 ms per frame at 640 wide, about +65 ms at 1080p on this machine.
   With the artefact settings of Experiment 11 the fix costs about +65 ms at 1080p even with
   `update_every` = 5; the colour smoothing alone is about 20 ms.
   Updating the transmission every 5 frames cuts the module from 89 to 30 ms per 1080p frame
   with no measurable quality loss (Experiment 10).
8. **Limits:** five stock clips with fake haze from the same model DCP assumes (best case for
   DCP), depth faked by image row, no clip with sky (the sky guard is untested), one real hazy
   clip of 34 s with one person walking, no company footage, and no unseen fake-haze clip left
   after the black-level term was added.

## Known problems found along the way

| Problem | Where | Status |
|---|---|---|
| Overexposed white room flagged as fog, and the fix harms it | Experiments 2, 7 | fixed by the black-level term (Experiment 8), thin margin |
| Haze fix loses one real person and adds two false boxes on the real clip | Experiment 9 | open; small sample |
| Coloured fringes around a moving person after the haze fix | Experiments 9, 11 | fine colour noise fixed (Experiment 11); wide smears only 9% smaller, still visible |
| Blocky brightness pattern from compression is amplified | Experiment 11 | open: colour smoothing does not touch L |
| Mild haze missed on clip1, clip3, clip5 | Experiment 1 | open |
| DCP slightly worse than no fix on mild bright scenes | Experiment 3, clip2 / clip4 mild | open |
| DCP darkens the picture (real clip 139 -> 91) | Experiment 6 | open: a mild brightness lift after dehazing could be tested |
| Real test clip `Clip haze.mp4` is cut off after 34 s | Experiment 6 | needs a complete copy from the source |
| OpenCV's FFV1 writer drops the last row / column of an odd frame size | `--lossless` | documented in `pipeline.py`; all test clips are even-sized |
| Timings on this machine vary 2-3x between identical runs | Experiment 4 | report repeated runs, not single numbers |

### Cause of the coloured fringes (real clip, frame 170)

Crop around the moving person (`out/haze/real/fringe_f170.jpg`: original, original with its
colour boosted 4x, haze fix, haze fix with this frame's own transmission, haze fix N = 5, and
the two transmission maps). Colour strength = distance from grey in LAB (a, b):

| | Mean | 99th percentile |
|---|---|---|
| Original | 5.4 | 26.2 |
| Haze fix, running-average transmission (as built) | 15.2 | 62.4 |
| Haze fix, transmission from this frame only | 14.3 | 58.7 |
| Haze fix, N = 5 | 15.1 | 62.2 |

- The green / purple blotches are **already in the source**: they appear in the original once
  its colour is boosted. They are compression artefacts (colour stored at lower resolution and
  smeared around moving objects): colour noise on moving pixels is 8.9 vs 5.1 on still pixels.
- The dehazing **multiplies every colour difference by 1/t** (about 2.2 here, up to 2.8),
  which makes them visible.
- **Transmission lag is a small part of it:** using this frame's own transmission changes the
  colour noise by only about 6% (15.2 -> 14.3); the two maps differ by 0.02 on average.
  N = 5 does not make it worse.
- Planned fix (not built): recover brightness (Y) with the full gain, but clean the colour
  channels (Cr, Cb) with a guided filter at half resolution (brightness as guide) and cap
  their gain at about 1.6x instead of 1/t; optionally clean more where the frame moved.

## Next tests

1. A complete copy of `Clip haze.mp4`, and more real fog / dirty-dome / smoke clips, including
   at least one outdoor clip **with sky** (the sky guard has not been tested).
2. A new unseen clip for the four-term score (clip5 has been seen), and a harder overexposure
   of a white room to test the black-level margin.
3. Person detection on the medium / heavy fake clips and on more real hazy clips with more
   people; trace the coloured fringes around moving people.
4. Whether a brightness lift after dehazing helps the real clip.
5. Build and test the colour-fringe fix (colour measures on moving / still pixels, SSIM on the
   fake clips must not drop by more than 0.005, ms per frame, before / after crops).
