"""Run from the project folder:   python -m pytest -q
These tests protect the behaviour the team has agreed on. Run them before every merge.
"""
import os
import sys

import cv2
import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from modules import REGISTRY                      # noqa: E402
from pipeline import load_routing, process_video  # noqa: E402

ROUTING = os.path.join(ROOT, "routing.yaml")


def textured(seed=0, size=(360, 480)):
    """A sharp, well-lit, textured test image."""
    rng = np.random.default_rng(seed)
    img = rng.integers(60, 200, (size[0], size[1], 3)).astype(np.float32)
    img = cv2.GaussianBlur(img, (0, 0), 1.2)
    for _ in range(25):
        x, y = int(rng.integers(0, size[1] - 60)), int(rng.integers(0, size[0] - 60))
        cv2.rectangle(img, (x, y), (x + 40, y + 40), tuple(float(v) for v in rng.integers(0, 255, 3)), -1)
    return img.clip(0, 255).astype(np.uint8)


def avg_score(module, images):
    m = REGISTRY[module]
    return float(np.mean([m.diagnose(i).score for i in images]))


IMAGES = [textured(s) for s in range(4)]


def test_lighting_score_rises_as_image_gets_darker():
    levels = [1.0, 0.6, 0.4, 0.25]
    scores = [avg_score("lighting", [(i * f).astype(np.uint8) for i in IMAGES]) for f in levels]
    assert scores == sorted(scores) and scores[-1] - scores[0] > 0.4, scores


def test_noise_score_rises_with_noise_level():
    rng = np.random.default_rng(1)
    scores = [avg_score("noise", [np.clip(i + rng.normal(0, s, i.shape), 0, 255).astype(np.uint8) for i in IMAGES])
              for s in (0, 5, 10, 20)]
    assert scores == sorted(scores) and scores[-1] - scores[0] > 0.3, scores


def test_blur_score_rises_with_blur_level():
    scores = [avg_score("sharpness", [cv2.GaussianBlur(i, (0, 0), s) if s else i for i in IMAGES])
              for s in (0, 1, 2, 4)]
    assert scores == sorted(scores) and scores[-1] - scores[0] > 0.3, scores


@pytest.mark.parametrize("name", ["lighting", "sharpness", "noise"])
def test_correct_keeps_size_and_type(name):
    m = REGISTRY[name]
    m.reset()
    frame = (IMAGES[0] * 0.4).astype(np.uint8)
    m.observe(frame)
    out = m.correct(frame)
    assert out.shape == frame.shape and out.dtype == np.uint8



def test_noise_running_sum_matches_the_frames_in_memory():
    """The running sum (kept only while the fix is used) must always equal the plain sum of
    the frames in memory, also after the fix was idle for a while."""
    from modules.noise import NoiseModule
    rng = np.random.default_rng(7)
    m = NoiseModule()
    for i in range(30):
        m.observe(rng.integers(0, 256, (24, 32, 3)).astype(np.uint8))
        if i in (3, 4, 5, 20, 21, 29):                            # used, idle for 14 frames, used again
            m.correct(m._buf[-1])
            assert np.array_equal(m._sum, np.stack(m._buf).astype(np.float32).sum(axis=0))
    assert m._sum is not None
    for _ in range(8):                                            # idle: the sum is dropped, observe stays cheap
        m.observe(rng.integers(0, 256, (24, 32, 3)).astype(np.uint8))
    assert m._sum is None

def test_lighting_fix_brightens_a_dark_frame():
    m = REGISTRY["lighting"]
    m.reset()
    dark = (IMAGES[0] * 0.3).astype(np.uint8)
    m.observe(dark)
    assert m.correct(dark).mean() > dark.mean() + 10


def test_temporal_denoising_reduces_noise():
    m = REGISTRY["noise"]
    m.reset()
    rng = np.random.default_rng(3)
    frames = [np.clip(IMAGES[0] + rng.normal(0, 10, IMAGES[0].shape), 0, 255).astype(np.uint8) for _ in range(6)]
    for f in frames:
        m.observe(f)
    before = m.diagnose(frames[-1]).details["noise_sigma"]
    after = m.diagnose(m.correct(frames[-1])).details["noise_sigma"]
    assert after < before * 0.7, (before, after)


def test_routing_table_is_complete_and_consistent():
    rows = load_routing(ROUTING)
    assert len(rows) == 16
    ids = [r["id"] for r in rows]
    assert len(ids) == len(set(ids))
    for r in rows:
        if r["status"] == "implemented":
            assert r["module"] in REGISTRY and 0 < r["threshold"] <= 1 and isinstance(r["order"], int)
        if r["status"] == "warn_only":
            assert r["module"] in REGISTRY and 0 < r["threshold"] <= 1
    orders = {r["id"]: r["order"] for r in rows if r["status"] == "implemented"}
    assert orders["grain"] < orders["poor_indoor_light"]      # denoise BEFORE brightening


def test_routing_auto_differs_from_default_only_where_intended():
    """routing_auto.yaml = routing.yaml + haze on (order 2), lighting moved to order 3, blur off,
    grain threshold 0.25."""
    auto = {r["id"]: r for r in load_routing(os.path.join(ROOT, "routing_auto.yaml"))}
    base = {r["id"]: r for r in load_routing(ROUTING)}
    assert auto.keys() == base.keys()
    changed = {i for i in base if auto[i] != base[i]}
    assert changed == {"fog", "poor_indoor_light", "blur", "grain"}, changed
    assert auto["grain"]["threshold"] == 0.25 and base["grain"]["threshold"] == 0.30
    assert auto["fog"]["module"] == "haze" and auto["fog"]["status"] == "implemented"
    assert auto["blur"]["status"] == "planned"                  # a teammate owns blur
    for i in ("window_backlight", "direct_sunlight"):
        assert auto[i]["status"] == "warn_only"
    for r in auto.values():
        if r["status"] in ("implemented", "warn_only"):
            assert r["module"] in REGISTRY
    o = {i: r["order"] for i, r in auto.items() if r["status"] == "implemented"}
    assert o["grain"] < o["fog"] < o["poor_indoor_light"]       # denoise, dehaze, then brighten


def test_pipeline_end_to_end(tmp_path):
    src = str(tmp_path / "clip.mp4")
    w = cv2.VideoWriter(src, cv2.VideoWriter_fourcc(*"mp4v"), 15, (160, 120))
    base = cv2.resize(IMAGES[0], (160, 120))
    for i in range(45):
        w.write((base * 0.3).astype(np.uint8))
    w.release()
    rep = process_video(src, str(tmp_path / "out"), sample_every=5, routing_path=ROUTING)
    assert len(rep["samples"]) == 9
    assert os.path.exists(rep["corrected_video"])
    assert {"summary", "stability", "speed"} <= set(rep)
    for s in rep["samples"]:
        assert all(0.0 <= v <= 1.0 for v in s["scores"].values())
        assert all(0.0 <= v <= 1.0 for v in s["scores_after"].values())
    light = [x for x in rep["summary"] if x["id"] == "poor_indoor_light"][0]
    assert light["mean_after"] < light["mean_before"]          # the fix must actually help here


def test_warn_only_rows_are_diagnosed_but_never_corrected(tmp_path):
    """A warn_only row must produce a warning on a backlit video, and the corrected video
    must be exactly the same as when that row is only 'planned'."""
    import yaml
    base = cv2.resize(textured(3), (160, 120)).astype(np.float32)
    frame = np.clip(base * 0.15, 0, 255)                          # dark room
    frame[:, :70] = np.clip(base[:, :70] * 2.5 + 60, 0, 255)       # bright window on the left
    src = str(tmp_path / "backlit.mp4")
    w = cv2.VideoWriter(src, cv2.VideoWriter_fourcc(*"mp4v"), 15, (160, 120))
    for _ in range(40):
        w.write(frame.astype(np.uint8))
    w.release()
    reps = {}
    for status in ("warn_only", "planned"):
        rows = load_routing(ROUTING)
        for r in rows:
            if r["id"] == "window_backlight":
                r["status"] = status
        path = str(tmp_path / f"routing_{status}.yaml")
        with open(path, "w") as f:
            yaml.safe_dump({"rows": rows}, f)
        reps[status] = process_video(src, str(tmp_path / status), sample_every=5, routing_path=path, lossless=True)
    warn = {x["id"]: x for x in reps["warn_only"]["warnings_summary"]}
    assert warn["window_backlight"]["active_share"] > 0
    assert warn.get("direct_sunlight", {"active_share": 0})["active_share"] == 0   # backlight is not overexposure
    assert "window_backlight" not in [x["id"] for x in reps["planned"]["warnings_summary"]]
    caps = [cv2.VideoCapture(reps[k]["corrected_video"]) for k in ("warn_only", "planned")]
    n = 0
    while True:
        (ok1, f1), (ok2, f2) = caps[0].read(), caps[1].read()
        if not (ok1 and ok2):
            break
        assert np.array_equal(f1, f2)                              # never corrected
        n += 1
    assert n == 40
    for k in ("samples",):
        a = [{x: v for x, v in s.items() if x not in ("warn_scores", "warn_details", "warnings")} for s in reps["warn_only"][k]]
        b = [{x: v for x, v in s.items() if x not in ("warn_scores", "warn_details", "warnings")} for s in reps["planned"][k]]
        assert a == b                                              # all old fields unchanged


def test_output_writers(tmp_path):
    """Lossless output (--lossless) must give back exactly the frames written (even sizes;
    OpenCV's FFV1 writer drops the last row/column of an odd size). The default output must
    be H.264 when ffmpeg exists (playable in browsers) and must accept odd sizes."""
    import shutil
    from pipeline import open_writer
    even = [textured(seed=i, size=(120, 160)) for i in range(5)]
    w, path, codec = open_writer(str(tmp_path), 15.0, 160, 120, lossless=True)
    assert codec == "ffv1" and path.endswith("corrected.avi")
    for f in even:
        w.write(f)
    w.release()
    cap = cv2.VideoCapture(path)
    for f in even:
        ok, back = cap.read()
        assert ok and np.array_equal(back, f)                               # bit-exact
    cap.release()

    frames = [textured(seed=i, size=(121, 161)) for i in range(5)]          # odd size on purpose
    w, path, codec = open_writer(str(tmp_path), 15.0, 161, 121)
    assert path.endswith("corrected.mp4")
    assert codec == ("h264" if shutil.which("ffmpeg") else "mp4v")
    for f in frames:
        w.write(f)
    w.release()
    cap = cv2.VideoCapture(path)
    ok, back = cap.read()
    assert ok and back.shape[0] >= 121 and back.shape[1] >= 161             # padded to even if H.264
    assert int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) == len(frames)
    cap.release()



def _overexpose(img, stops):
    """Same as make_overexposed_clip.py: sRGB -> linear -> x 2^stops -> sRGB, clipped."""
    x = np.arange(256) / 255.0
    lin = np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4) * 2.0 ** stops
    srgb = np.where(lin <= 0.0031308, lin * 12.92, 1.055 * np.power(np.minimum(lin, 1.0), 1 / 2.4) - 0.055)
    return cv2.LUT(img, np.clip(np.round(srgb * 255), 0, 255).astype(np.uint8))


OVER_FIXES = ["overexposure", "overexposure_pull", "overexposure_gamma", "overexposure_reinhard"]


def test_overexposure_score_and_details():
    normal = [cv2.resize(i, (320, 240)) for i in IMAGES]
    over = [_overexpose(i, 2.0) for i in normal]
    assert avg_score("overexposure", normal) < 0.1
    assert avg_score("overexposure", over) >= 0.5
    d = REGISTRY["overexposure"].diagnose(over[0]).details
    for k in ("near_white_share", "mean_brightness", "contrast_spread", "clipped_share", "white_out_share"):
        assert k in d, k
    assert d["clipped_share"] > 0.05 and d["white_out_share"] <= d["clipped_share"]
    dark_backlit = (normal[0] * 0.3).astype(np.uint8)
    dark_backlit[:, :64] = 255                                       # white window (20%), dark room
    assert REGISTRY["overexposure"].diagnose(dark_backlit).score == 0.0


@pytest.mark.parametrize("name", OVER_FIXES)
def test_overexposure_fixes_darken_and_keep_size(name):
    m = REGISTRY[name]
    m.reset()
    frame = _overexpose(cv2.resize(IMAGES[1], (320, 240)), 2.0)
    for _ in range(5):
        m.observe(frame)
    out = m.correct(frame)
    assert out.shape == frame.shape and out.dtype == np.uint8
    assert out.mean() < frame.mean() - 10
    assert np.array_equal(m.correct(frame), out)                   # correct() does not change the state
    lut = m._lut
    assert np.all(np.diff(lut.astype(int)) >= 0)                   # the curve never reverses


def test_overexposure_clip_modes():
    from modules.overexposure import exposure_curve, CLIP_OUT, CLIPPED
    keep, pull = exposure_curve(1.5, "keep"), exposure_curve(1.5, "pull")
    assert keep[CLIPPED] == keep[255] == CLIP_OUT                  # clipped white kept bright
    assert pull[255] < 200                                         # pulled down with the rest
    assert np.array_equal(keep[:150], pull[:150])                  # below the knee they are the same
    assert np.array_equal(exposure_curve(0.0), np.arange(256))    # 0 stops = unchanged

def test_zerodce_colour_transfer_keeps_the_original_hue():
    from modules.lighting_zerodce import keep_colour
    rng = np.random.default_rng(5)
    original = rng.integers(40, 80, (50, 60, 3)).astype(np.uint8)
    tinted = np.clip(original.astype(np.float32) * np.array([1.4, 1.6, 2.4]), 0, 255).astype(np.uint8)   # pretend network output with a colour cast
    out = keep_colour(original, tinted)
    assert out.mean() > original.mean() * 1.3                              # it brightened
    o_ratio = original[..., 0].astype(float) / original[..., 1]
    n_ratio = out[..., 0].astype(float) / np.maximum(out[..., 1], 1)
    assert np.allclose(o_ratio, n_ratio, rtol=0.08)                        # blue:green ratio unchanged = no colour cast


# --- Zero-DCE++ STABLE version (needs torch + weights; skipped otherwise) ---------------
def _zerodce_ready():
    try:
        import torch  # noqa: F401
        from modules.lighting_zerodce import WEIGHTS
        return os.path.exists(WEIGHTS)
    except (ImportError, OSError):     # OSError: torch installed but its DLLs blocked (e.g. Windows Application Control)
        return False


needs_zerodce = pytest.mark.skipif(not _zerodce_ready(), reason="torch or Zero-DCE++ weights missing")


def test_zerodce_curve_is_monotonic_and_keeps_black_and_white():
    from modules.lighting_zerodce import curve_from_pair
    rng = np.random.default_rng(1)
    y_in = rng.integers(0, 120, 5000).astype(np.uint8)
    y_out = np.clip(y_in.astype(np.float32) * 2.2 + rng.normal(0, 6, 5000), 0, 255)   # noisy brightening
    c = curve_from_pair(y_in, y_out)
    assert c[0] == 0 and abs(c[255] - 255) < 1e-3
    assert np.all(np.diff(c) >= 0)                       # brighter in -> never darker out
    assert 1.8 < c[60] / 60 < 2.6                         # it measured the ~2.2x lift


def test_zerodce_curve_never_pushes_a_frame_above_target():
    from modules.lighting_zerodce import limit_curve, TARGET_MEAN
    gray = np.full((50, 50), 100, np.uint8)               # an already well-lit frame
    strong = np.clip(np.arange(256, dtype=np.float32) * 2.0, 0, 255)
    limited = limit_curve(strong, gray)
    assert abs(limited[100] - TARGET_MEAN) < 1.0


@needs_zerodce
def test_zerodce_stable_does_not_pulse_when_part_of_the_scene_changes():
    """A big dark region grows and shrinks (like stress_pulse). The brightening curve must
    stay put, so the part of the picture that never changes must keep its brightness."""
    m = REGISTRY["lighting_zerodce_stable"]
    m.reset()
    base = (cv2.resize(IMAGES[1], (240, 180)) * 0.3).astype(np.uint8)
    steady = []
    for i in range(60):
        f = base.copy()
        w = int(110 + 100 * np.sin(i / 4.0))
        f[:, :w] = (f[:, :w] * 0.4).astype(np.uint8)       # changing region on the left
        m.observe(f)
        steady.append(float(m.correct(f)[:, 225:].mean()))  # right edge never changes
    steady = np.array(steady[10:])
    assert steady.mean() > base[:, 225:].mean() * 1.3     # it brightened
    assert steady.std() < 1.5                             # and did not pulse


@needs_zerodce
def test_zerodce_stable_correct_is_repeatable_and_keeps_colour():
    m = REGISTRY["lighting_zerodce_stable"]
    m.reset()
    dark = (IMAGES[2] * 0.3).astype(np.uint8)
    m.observe(dark)
    a, b = m.correct(dark), m.correct(dark)
    assert np.array_equal(a, b)                           # no hidden state changes in correct()
    assert a.shape == dark.shape and a.dtype == np.uint8
    mask = dark.min(axis=2) > 10
    o = dark[..., 0][mask].astype(float) / dark[..., 1][mask]
    n = a[..., 0][mask].astype(float) / np.maximum(a[..., 1][mask], 1)
    assert np.median(np.abs(o - n) / o) < 0.08            # blue:green ratio unchanged
