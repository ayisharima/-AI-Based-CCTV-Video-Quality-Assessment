# How to run

Exact commands for this branch (`noise-tuning`, which contains every finished branch). Run them
from the project folder. GUIDE.md explains the design; the `RESULTS*.md` files hold the test results.

## 1. Install

```
pip install -r requirements.txt
```

ffmpeg must be on the PATH: the pipeline writes `corrected.mp4` as H.264 through it (without
ffmpeg it falls back to OpenCV's `mp4v`, which may not play in a browser), and the clip makers use
it. torch is only needed for the Zero-DCE++ lighting rival (`python get_zerodce.py` downloads its
code and weights); the tests skip those parts if torch does not load.

## 2. Check that everything works

```
python -m pytest -q
```

Expected on this branch: 23 passed, 2 skipped (the 2 skips need the Zero-DCE++ weights).

## 3. Run one video

```
python pipeline.py samples/clip1.mov out/clip1                       product default (routing.yaml)
python pipeline.py samples/clip1.mov out/clip1 routing_auto.yaml     every tested fix allowed
python pipeline.py samples/clip1.mov out/clip1 routing.yaml --lossless
```

- Third argument: the routing file (default `routing.yaml`).
- Output folder: `report.json` (scores, which fixes ran, warnings, stability, ms per frame,
  `video_codec`) and `corrected.mp4`.
- `--lossless` writes `corrected.avi` (FFV1) instead, for measuring and detection tests. It does
  not play in browsers.

## 4. Dashboard

```
python -m streamlit run app.py
```

Panel A shows the scores, findings, camera advice and warnings: backlight, and direct sunlight with
the share of the picture clipped white (labelled "experimental: tuned on simulated clips"). Panel B
shows the original and corrected video.

## 5. Many videos and measurements

```
python run_batch.py my_videos batch_out                                  every video in a folder -> batch_summary.csv
python compare_to_reference.py clean.mp4 out/x/corrected.mp4             brightness, white share, colour shift, PSNR vs a reference
python detect_compare.py normal.mp4 dark.mp4 out/x/corrected.mp4         YOLO person detections: normal vs damaged vs fixed
python check_module.py lighting good_frames bad_frames                   scores per image
python calibrate.py lighting goodA badA goodB badB                       choose and verify a threshold
python compare_fixes.py lighting bad_frames out/fixes                    rival fixes side by side
```

## 6. Make test clips

The clips in `samples/` are not in git (too large). Make them from a clean clip:

```
python make_haze_clip.py samples/clip1.mov samples/clip1_haze_clean.mov --level clean          reference (same size and encoding, no haze)
python make_haze_clip.py samples/clip1.mov samples/clip1_haze_medium.mov --level medium        mild / medium / heavy
python make_overexposed_clip.py samples/clip1.mov samples/clip1_over_hard.mov --level hard      mild / medium / hard (+0.8 / +1.5 / +2.2 stops)
python make_hard_dark.py samples/clip1_haze_clean.mov samples/clip1_grain_medium.mov 1.0 10    grain: brightness 1.0, noise 5 / 10 / 20
python make_hard_dark.py samples/clip1_haze_clean.mov samples/clip1_dark_hard.mov 0.15 4       dark hard (dark easy: 0.3 0)
python make_stress_clips.py photo.png                                                          stress clips for stability
```

The backlit clips were made with `make_backlight_clip.py`, which is only on the `exposure-module`
branch.

## 7. Routing files

Every routing file has the same 16 rows (one per researched problem). Only the rows listed below
are switched on; all other rows are `planned` and only show camera advice. Under "status",
"implemented" means diagnosed and corrected; `warn_only` means diagnosed and shown with its
advice, never corrected. "Forced" means threshold 0.00: the fix switches on at the second sample
and stays on, so a fix can be measured on every clip.

| File | What is switched on | Use |
|---|---|---|
| `routing.yaml` | noise 0.30, lighting 0.35, blur (sharpness) 0.50; warn_only: direct sunlight (overexposure 0.50), window backlight (exposure 0.40) | **Product default.** Do not change without results |
| `routing_auto.yaml` | noise **0.25**, haze 0.50 (fog), lighting 0.35; the same two warn_only rows; blur planned | Every tested fix together (`RESULTS_auto.md`). Blur is left out because a teammate owns it. The 0.25 noise threshold comes from simulated noise only |
| `routing_haze.yaml` | noise 0.30, haze 0.50 | Haze test (`RESULTS_haze.md`) |
| `routing_haze_forced.yaml` | noise 0.30, haze forced | Haze fix measured on every clip |
| `routing_haze_clahe_forced.yaml` | noise 0.30, haze_clahe forced | Rival haze fix (CLAHE) |
| `routing_haze_stretch_forced.yaml` | noise 0.30, haze_stretch forced | Rival haze fix (contrast stretch) |
| `routing_overexposure.yaml` | noise 0.30, overexposure 0.50 (corrected, not warn_only) | Overexposure test (`RESULTS_overexposure.md`) |
| `routing_overexposure_forced.yaml` | noise 0.30, overexposure forced | Overexposure fix ("pull", the default) on every clip |
| `routing_overexposure_pull_forced.yaml` | noise 0.30, overexposure_pull forced | Same as above since pull became the default |
| `routing_overexposure_gamma_forced.yaml` | noise 0.30, overexposure_gamma forced | Rival: gamma |
| `routing_overexposure_reinhard_forced.yaml` | noise 0.30, overexposure_reinhard forced | Rival: Reinhard highlight compression |
| `routing_dce.yaml` | noise 0.30, lighting_zerodce 0.35, blur 0.50 | Zero-DCE++ instead of the plain lighting fix (needs torch) |
| `routing_dce_color.yaml` | noise 0.30, lighting_zerodce_color 0.35, blur 0.50 | Same, original colours kept |
| `routing_dce_lighting_only.yaml` | lighting_zerodce only | Zero-DCE++ alone |
| `routing_dce_color_lighting_only.yaml` | lighting_zerodce_color only | Same, original colours kept |

## 8. Branches and pull-request order

All branches are on the fork. Every finished branch builds on the one before it, so open the PRs
in this order. Each PR contains only its own commits once the previous PR is merged. Use **merge
commits, not squash**: a squash merge gives the commits new IDs, and the next PR then conflicts.

| PR | Branch | Builds on | What it adds |
|---|---|---|---|
| 1 | `writer-pr` | main | H.264 output through ffmpeg and `--lossless` FFV1; `first_frame.jpg` ignored |
| 2 | `haze-module` | main | Haze module (dark channel prior) with CLAHE and stretch rivals, `make_haze_clip.py`, `RESULTS_haze.md`; dashboard can choose the routing table and plays the corrected video |
| 3 | `warn-only` | haze-module | `warn_only` status (diagnose and advise, never correct); window backlight as warn_only; tests skip Zero-DCE when torch fails to load; GUIDE note on H.264 playback |
| 4 | `overexposure-module` | warn-only | Overexposure module ("pull" default) with gamma and Reinhard rivals, `RESULTS_overexposure.md` |
| 5 | `overexposure-warn` | overexposure-module | Direct sunlight as warn_only in `routing.yaml`; dashboard shows the clipped-white share |
| 6 | `backlight-fix` | overexposure-warn | Backlight warning no longer fires on overexposed (bright) video |
| 7 | `auto-routing` | backlight-fix | `routing_auto.yaml`, `RESULTS_auto.md` |
| 8 | `noise-tuning` | auto-routing | Noise fix: no ghosting around slow movement; about 5x faster at 640 wide and 4.4x at 1080p; noise threshold 0.25 in `routing_auto.yaml` only; this file |
| - | `exposure-module` | main | **Not for a PR.** Early exposure experiments (CLAHE and gamma backlight fixes, `RESULTS_exposure.md`, `check_video.py`, `make_backlight_clip.py`). The finished backlight work is in PRs 3 and 6 |

The writer commit also appears at the start of `haze-module` (same change, different commit ID).
Merging PR 1 first and then the rest in order was checked with trial merges and is clean. If PR 1
is skipped, PRs 2-8 still merge cleanly on their own and include the writer change.

Blur (`modules/sharpness.py`) and the lighting module belong to teammates and are not changed on
any of these branches.
