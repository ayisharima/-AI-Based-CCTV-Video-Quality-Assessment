# Results log: all tested fixes together (routing_auto.yaml) and the noise module alone

Date: 2026-12-18   Author: Ayisha Rima   Project: CCTV Stream Diagnosis & Enhancement

All numbers were measured with the project's own `pipeline.py` (lossless FFV1 output,
`--lossless`, diagnosis every 15th frame) plus small measurement scripts that only read the clips
and outputs. Every test clip except `clip new.mp4` and `Clip haze.mp4` is simulated (darkened,
noise added, hazed or overexposed by script). The machine was busy during the batch, so ms per
frame is only comparable within one run, not between runs.

**Blur is not included.** The blur module (`sharpness`) is owned by a teammate and is not part of
this test: in `routing_auto.yaml` the blur row stays `planned` (off), `sharpness.py` was not
changed, and blur is left out of the stacking tests.

## Setup

`routing_auto.yaml` = `routing.yaml` (unchanged, still the product default) with three rows changed:

| Row | Module | routing.yaml | routing_auto.yaml |
|---|---|---|---|
| grain | noise | on, 0.30, order 1 | on, 0.30, order 1 |
| fog | haze | planned | **on, 0.50, order 2** |
| poor_indoor_light | lighting | on, 0.35, order 2 | on, 0.35, **order 3** |
| blur | sharpness | on, 0.50, order 3 | **planned** (teammate) |
| window_backlight | exposure | warn_only, 0.40 | warn_only, 0.40 |
| direct_sunlight | overexposure | warn_only, 0.50 | warn_only, 0.50 |

Order: denoise, then dehaze (the haze method assumes the raw picture), then brighten. All rows
are still diagnosed on the original frame; the order only decides how the fixes are chained.
The exposure module used here includes the brightness gate from branch `backlight-fix`.

New clips (made for this test, kept in `samples/`, not committed), all from `clipN_haze_clean.mov`
with `make_hard_dark.py`:

| Set | Brightness | Noise sigma (grey levels) |
|---|---|---|
| `clipN_grain_mild` / `_medium` / `_hard` | x1.0 | 5 / 10 / 20 |
| `clipN_dark_easy` | x0.3 | 0 (as RESULTS.md Experiment 1) |
| `clipN_dark_hard` | x0.15 | 4 (as RESULTS.md Experiment 3) |

The noise is new for every frame (sensor-like) and the clips are saved at crf 10, which softens
it a little. Reference for SSIM / PSNR: the clean clip.

## Experiment 1: which fixes switch on (routing_auto.yaml)

Share of samples each fix was applied, clips 1-5 (range or count). "Together" = two fixes applied
at the same sample. SSIM / PSNR (dB) against the clean clip, mean of clips 1-5: input -> output.

| Set | Grain | Haze | Lighting | Together | Warnings | SSIM / PSNR in -> out |
|---|---|---|---|---|---|---|
| clean | 0 | 0 | 0 | - | none | unchanged |
| dark easy (x0.3) | 0 | 0 | 97-99% | - | none | 0.392 / 9.0 -> 0.794 / 16.2 |
| dark hard (x0.15 + noise 4) | 97-99% | 0 | 97-99% | **grain + lighting 97-99%** | none | 0.162 / 7.3 -> 0.627 / 12.8 |
| grain mild (sigma 5) | 0 | 0 | 0 | - | none | 0.925 / 35.0 (unchanged) |
| grain medium (sigma 10) | 4 of 5 (clip2 never) | 0 | 0 | - | none | 0.783 / 30.3 -> 0.889 / 33.2 |
| grain hard (sigma 20) | 97-99% | 0 | 0 | - | none | 0.539 / 24.7 -> 0.788 / 29.9 |
| haze mild | 0 | 2 of 5 (clip2, clip4) | 0 | - | none | 0.833 / 15.9 -> 0.849 / 17.3 |
| haze medium | 0 | 97-99% | 0 | - | none | 0.712 / 11.5 -> 0.877 / 19.9 |
| haze heavy | 0 | 97-99% | 0 | - | none | 0.597 / 9.0 -> 0.777 / 14.1 |
| overexposed mild | 0 | 0 | 0 | - | direct sunlight clips 2, 4, 5; backlight clip1; none clip3 | unchanged |
| overexposed medium | 0 | 0 | 0 | - | direct sunlight clips 2-5; backlight clip1 | unchanged |
| overexposed hard | 0 | 0 | 0 | - | direct sunlight 97-99% all; backlight also clip1 (35%) | unchanged |
| backlit hard | 0 | 0 | clip1 98%, clip3 95% | - | backlight 82-99% all | 0.336 / 9.3 -> 0.391 / 9.9 |
| `clip new.mp4` (real, dark, backlit) | 0 | 0 | 94% | - | **none** | no reference |
| `Clip haze.mp4` (real hazy, 1080p) | 0 | 97% | 0 | - | none | no reference |

- **No fix and no warning on any clean clip.**
- **The only fixes that ran together were grain + lighting, on the dark noisy clips** (the intended
  order: denoise, then brighten). Haze and lighting never ran together; no hazy clip switched
  lighting on and no dark clip switched haze on.
- **The skip rule never rejected a fix** (0 samples on every clip).
- **Regressions** (another score worse by more than 0.15 after all fixes): only the grain score, on
  dark hard clip1 and backlit hard clip1 (39 samples each). Brightening makes the noise that is
  left more visible to the grain score.
- **Overexposed clips get no fix, only a warning.** clip1 (dark garage, white door) gets the
  backlight warning instead at mild and medium, as expected (RESULTS_overexposure.md); clip3 mild
  is the known miss.
- **Backlit clips:** the backlight warning fires on all five; lighting also brightens clip1 and
  clip3 (fix plus warning). The real backlit clip gets lighting but no backlight warning (the known
  miss of the backlight detector on real footage).
- Speed: real hazy clip at 1080p 117.3 ms per frame (stability ratio 1.28, just above the 1.2
  target); 640-wide clips 11-66 ms (busy machine).

## Experiment 2: does stacking grain + lighting help? (dark hard)

Each fix alone and both, SSIM / PSNR against the clean clip, mean of clips 1-5. Mean error
(grey levels) around moving people (from the clean clip) and in the still background.

| | SSIM / PSNR | Error around people | Error in background |
|---|---|---|---|
| no fix | 0.162 / 7.3 | 87.2 | 93.4 |
| grain alone | 0.161 / 7.3 | 87.6 | 93.7 |
| lighting alone | 0.488 / 12.8 | 41.8 | 44.5 |
| **grain + lighting (auto)** | **0.631 / 12.9** | 41.2 | 42.9 |

Stacking is better than lighting alone on every clip (SSIM +0.12 to +0.16), and the error around
moving people is within 1 grey level of lighting alone (clip1 +0.6, the others equal or lower). Grain alone leaves the picture dark, so against the clean clip it
cannot score better than no fix. (Experiment 1 gives 0.627 for the same runs: the measurement there
starts at frame 0, here at frame 5.)

## Experiment 3: the noise module alone

Grain on only (other fixes off; the two warnings on). Control = grain off. Forced = threshold 0.
SSIM / PSNR against the clean clip (dark hard: against the clean clip x 0.15 without noise, since
the noise fix does not brighten). Mean of clips 1-5.

| Set | Grain score | Auto: on | Control | Auto | Forced |
|---|---|---|---|---|---|
| clean | 0.00-0.11 | 0 of 5 | 1.000 | 1.000 | 0.991 / 50.6 |
| mild (sigma 5) | 0.09-0.24 | 0 of 5 | 0.925 / 35.0 | 0.925 / 35.0 | 0.967 / 36.0 |
| medium (sigma 10) | 0.27-0.46 | 4 of 5 | 0.783 / 30.3 | 0.890 / 33.2 | 0.921 / 34.0 |
| hard (sigma 20) | 0.62-0.88 | 5 of 5 | 0.539 / 24.7 | 0.790 / 29.9 | 0.790 / 29.9 |
| dark hard | 0.36-0.50 | 5 of 5 | 0.892 / 36.6 | 0.943 / 38.0 | 0.943 / 38.0 |

Error (grey levels, mean of clips 1-5) around moving people / in the still background / worst 1%
around people:

| Set | Control | Fix (forced) |
|---|---|---|
| clean | 0 / 0 / 0 | **2.0 / 0.4 / 19.0** |
| mild | 3.6 / 3.6 / 10.3 | 4.2 / 3.1 / 20.2 |
| medium | 6.2 / 6.2 / 17.4 | 5.3 / 3.8 / 21.0 |
| hard | 11.6 / 11.8 / 32.5 | 8.4 / 6.2 / 28.2 |
| dark hard | 2.9 / 3.0 / 8.1 | 2.9 / 2.7 / 9.8 |

ms per frame (control -> fix on, clips 1-5): about 17-39 -> 42-67 at 640 wide (+18 to +40 ms).

### Findings and problems (before the ghosting fix in Experiment 4)

- **It works where it switches on:** hard grain SSIM 0.539 -> 0.790, medium 0.783 -> 0.890; the
  background error halves. Around moving people the fix keeps the current (noisy) frame by design,
  so the gain there is smaller (11.6 -> 8.4 at hard).
- **Ghosting / smearing on slow, low-contrast motion.** On a clean clip any error is made by the fix:
  it adds 2.0 grey levels on average and up to 19 (worst 1%) around moving people, almost nothing
  in the background. On clip2 the slowly swinging glass door leaves faint ghost images and blotchy
  patches (`out/noise/crops/clip2_haze_clean_f135.jpg`): a change smaller than the 15-grey-level
  motion test is treated as still and averaged over 5 frames, while the parts that pass the test
  are kept, giving a patchwork.
- **Dark footage:** almost nothing passes the motion test (0.1-0.2% of pixels against 2-4% at
  normal light), because darkening shrinks every difference. Measured effect here is small (worst
  1% around people 8.1 -> 9.8), but people in dark footage are averaged more than in bright footage.
- **Threshold 0.30 misses grain the fix would help:** all mild clips (scores 0.09-0.24; forced:
  SSIM 0.925 -> 0.967) and clip2 medium (score 0.27; forced 0.761 -> 0.918).
- **Speed:** the fix more than doubles the time per frame at 640 wide.
- **clip5** is the worst case: 45% of its clean frames count as moving (camera flicker), and forced
  on mild grain it lowers PSNR (35.0 -> 33.8).
- Noise alone does not break the motion test: even at sigma 20 the share of pixels counted as moved
  barely changes (clip1: 3.8% clean -> 4.6% hard).

## Experiment 4: ghosting fix in noise.py (options A + B)

Change: "moved" is judged against the frame's own noise. Threshold = max(3, 1.6 x median of the
7x7-blurred difference from the 5-frame mean) instead of a fixed 15 grey levels (A), and between
the threshold and twice the threshold the current frame is blended in gradually instead of a hard
mask (B). Why 1.6: on still areas pure noise stays below about 1.4 x the median at every noise
level tested. The threshold becomes about 3 on clean and dark clips, 7.5 on medium grain and 15 on
hard grain.

Same noise-alone set and measures as Experiment 3, fix forced on, mean of clips 1-5. Error in grey
levels against the clean clip (dark hard: clean x 0.15).

| Set | No fix | Old fix SSIM / PSNR | New fix SSIM / PSNR | Around people old -> new | Worst 1% around people | Background |
|---|---|---|---|---|---|---|
| clean | 1.000 | 0.991 / 50.6 | **0.997 / 55.9** | **2.00 -> 0.41** | **19.0 -> 4.1** | 0.42 -> 0.41 |
| mild | 0.925 / 35.0 | 0.967 / 36.0 | 0.970 / 36.5 | 4.23 -> 3.55 | 20.2 -> 10.4 | 3.10 -> 3.09 |
| medium | 0.783 / 30.3 | 0.921 / 34.0 | 0.922 / 34.1 | 5.30 -> 5.09 | 21.0 -> 16.9 | 3.84 -> 3.84 |
| hard | 0.539 / 24.7 | 0.790 / 29.9 | **0.793 / 30.0** | 8.43 -> 7.91 | 28.2 -> 27.9 | 6.15 -> 6.15 |
| dark hard | 0.892 / 36.6 | 0.943 / 38.0 | 0.944 / 38.2 | 2.95 -> 2.73 | **9.8 -> 7.2** | 2.70 -> 2.70 |

All four pass conditions met: clean-clip error around people below the old 2.0 / 19 (now 0.41 /
4.1); no visible ghost on the clip2 glass door (`out/noise_v2/crops/clip2_door_f135.jpg`: clean /
old / new / old error x4 / new error x4); hard-grain SSIM within 0.01 of 0.790 (0.793); dark hard
worst 1% around people at or below 9.8 (7.2). The background is denoised exactly as before; all of
the change is around moving things. clip5 (camera flicker) is damaged less: clean 0.970 -> 0.992,
and on mild grain PSNR now rises (old 33.8, new 35.7, no fix 35.0). No slowdown could be measured
(busy machine; see Experiment 6 for timing).

## Experiment 5: grain threshold 0.25 vs 0.30

Per-sample grain scores, lowest to highest per clip (Experiment 1 runs):

| Set | Scores |
|---|---|
| clean | 0.00-0.12 |
| mild grain | 0.09-0.26 |
| medium grain | 0.26-0.48 (clip2: 0.26-0.27) |
| dark easy, hazy, real clips | 0.12 at most |
| overexposed | up to 0.20 (clip4) |
| backlit hard | clip1 0.20-0.29, clip3 0.21-0.24, others 0.14 at most |

Noise-alone set, new fix, auto:

| Set | Fix on at 0.30 | Fix on at 0.25 | SSIM 0.30 -> 0.25 |
|---|---|---|---|
| clean | 0 of 5 | 0 of 5 | 1.000 -> 1.000 |
| mild | 0 of 5 | 0 of 5 | unchanged |
| medium | 4 of 5 (clip2 off) | **5 of 5** | clip2 0.761 -> 0.918; mean 0.891 -> 0.922 |
| hard | 5 of 5 | 5 of 5 | 0.793 |
| dark hard | 5 of 5 | 5 of 5 | 0.944 |

At 0.25 mild grain still never switches the fix on (clip1's samples peak at 0.26, but the score
smoothing and the two-samples-in-a-row rule keep it off). Backlit hard clip1 (up to 0.29) does
switch grain on at 0.25, so it was run through `routing_auto.yaml` both ways (new noise fix, against
the clean clip):

| Backlit hard clip1 | Grain off (0.30) | Grain on (0.25) |
|---|---|---|
| grain / lighting on | 0% / 98% | 98% / 98% |
| SSIM / PSNR | 0.472 / 12.5 | **0.585 / 12.6** |
| error around people (worst 1%) | 44.3 (129) | 43.8 (129) |
| background error | 44.1 | 42.7 |
| regressions | 39 | **0** |
| stability ratio (relative) | 0.60 | 0.22 |

Grain on does not make it worse: lighting brightens the noisy dark room, and denoising first removes
the grain-score regressions. Cost: 53 -> 97 ms per frame in that run (busy machine).

**`routing_auto.yaml` now uses 0.25; `routing.yaml` (the product default) stays at 0.30.** The
threshold comes from **simulated** noise (Gaussian, added by script); real camera and compression
noise may score differently, so it has to be checked on real footage before the default changes.

## Known limitation of the lighting module: backlit windows

The lighting module belongs to a teammate and was not changed. On backlit clips `routing_auto.yaml`
switches lighting on (backlit hard clip1 98%, clip3 95%, real `clip new.mp4` 94%). The window area
(input grey >= 200), every 5th frame:

| Clip | Window share of frame | Pure white in window | Window detail (7x7 std) | Clipped, whole frame | Rest of frame |
|---|---|---|---|---|---|
| backlit hard clip1 | 9.8% | 81.6% -> 88.3% | 11.1 -> 7.1 | 9.5% -> 9.7% | +35 grey |
| backlit hard clip3 | 11.3% | 41.1% -> 46.4% | 13.2 -> 9.2 | 12.1% -> 12.5% | +31 grey |
| `clip new.mp4` (real) | 2.2% | 26.5% -> 40.9% | 15.4 -> 9.0 | 1.1% -> 1.3% | +55 grey |

- **The window loses 30-40% of its remaining detail** and gets 5-14 points more pure white; on the
  real clip the brightest panes and the sun flare grow slightly. Over the whole frame the clipped
  share barely changes, because the window is small.
- **On the real clip the brightened room gets a green-yellow cast and visible compression blocks**
  in the shadows.
- The room itself gains far more (+31 to +55 grey levels). Frames: `out/auto/window/clip_new.jpg`,
  `backlit_hard_clip1.jpg`, `backlit_hard_clip3.jpg`.

## Experiment 6: speed of the noise fix

Two changes, each its own commit:

1. **Running sum** (`49c25e3`): the 5-frame total is kept up to date instead of being rebuilt every
   frame. Output identical. It is dropped after 5 frames without a correction, so the cost while
   the fix is off is unchanged.
2. **OpenCV calls instead of numpy** (`37cc9cb`) for the mean, the motion weights and the blend.
   Output within 2 grey levels (mean 0.4), because results are now rounded instead of cut off.

Rejected: running the motion test on a smaller copy. At 640 wide it saved almost nothing; at 1080p
(motion test at 640 wide) the worst 1% error around people on clean clips doubled (clip2 3.3 -> 6.7,
clip5 3.4 -> 6.2), i.e. the ghosting came back. Skipped: the start-up path (fewer than 3 frames
buffered), which was used in 0 of 623 corrections in pipeline runs.

Module time per frame (observe + correct, clip1 hard grain, 1080p = upscaled frames), interleaved
repeats, median of 10 rounds:

| Version | 640x360 | 1920x1080 |
|---|---|---|
| before | 33.2 ms | 286 ms |
| + running sum | 24.3 ms | 168 ms |
| + OpenCV (final) | 6.4 ms | 65 ms |
| **speed-up** | **about 5x** | **about 4.4x** |

**The machine was busy** (CPU load 5-100% before the runs, 16-48% after; VS Code, Chrome and a VPN
client running) and every version ran slower than in earlier sessions (the "before" time at 640 was
17.5 ms then). Two runs gave the same ratios, so quote the ratios, not the milliseconds. Pipeline
times from the re-run below were not interleaved and are not reliable either.

Re-run of the noise-alone set with the final code (mean of clips 1-5; before = Experiment 4 code):

| Set | Run | SSIM | Error around people | Worst 1% | Background | Fix on |
|---|---|---|---|---|---|---|
| clean | forced | 0.997 -> 0.997 | 0.41 -> 0.37 | 4.1 -> 4.0 | 0.41 -> 0.40 | - |
| clean | auto 0.25 / 0.30 | 1.000 (never on) | 0 | 0 | 0 | 0% |
| mild | forced | 0.970 -> 0.971 | 3.55 -> 3.41 | 10.4 -> 10.2 | 3.09 -> 2.80 | - |
| mild | auto 0.25 / 0.30 | unchanged (never on) | | | | 0% |
| medium | auto 0.25 | 0.922 -> 0.923 | 5.09 -> 4.96 | 16.9 -> 16.7 | 3.84 -> 3.64 | 98% |
| medium | auto 0.30 | 0.891 -> 0.891 | 5.29 -> 5.19 | 17.1 -> 17.0 | 4.32 -> 4.16 | 78% |
| hard | forced / auto | 0.793 -> 0.793 | 7.91 -> 7.83 | 27.9 -> 27.8 | 6.15 -> 6.05 | 98% |
| dark hard | forced / auto | 0.944 -> 0.954 | 2.73 -> 2.45 | 7.2 -> 6.8 | 2.70 -> 2.37 | 98% |

Every row is the same or slightly better (rounding helps most on dark hard); how often grain
switches on is unchanged. The clip2 glass-door crop still shows no ghost
(`out/noise_v3/crops/clip2_door_f135.jpg`).

## Conclusions

1. **All tested fixes can run together** on these clips: clean clips get nothing, each degraded set
   gets the fix it needs, and the only stacking (grain + lighting on dark noisy clips) is better
   than lighting alone.
   The lighting module brightens backlit rooms at the cost of the window (see the known limitation).
2. **Blur is not included** (teammate's module). Its known misfire on dark clips (RESULTS.md) has
   not been retested here.
3. **The noise fix:** the ghosting on slow low-contrast motion is fixed (Experiment 4), and
   `routing_auto.yaml` uses threshold 0.25 so medium grain is no longer missed (Experiment 5;
   simulated noise only, `routing.yaml` stays 0.30). The fix is now about 5x faster at 640 wide
   and 4.4x at 1080p (Experiment 6).
4. Limits: simulated degradations (except the two real clips), one machine under load, no person
   detection check in this test.
