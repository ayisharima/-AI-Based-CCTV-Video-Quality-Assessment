"""Two-panel dashboard (v1 skeleton).  Run:  streamlit run app.py
Panel A = diagnostics (scores over time, what was found, camera advice)
Panel B = original vs corrected frames side by side
"""
import glob
import os
import tempfile

import pandas as pd
import streamlit as st

from pipeline import process_video

# Extra label shown with a warning, per routing row id.
WARNING_NOTES = {"window_backlight": "experimental: tuned on simulated clips, may miss real backlight",
                 "direct_sunlight": "experimental: tuned on simulated clips"}


def clipped_text(rep, rid):
    """For an overexposure warning: how much of the picture is clipped, averaged over the
    samples where the warning was on. Empty if the row reports no clipped share."""
    d = [s["warn_details"][rid] for s in rep["samples"]
         if rid in s.get("warnings", []) and "clipped_share" in s["warn_details"].get(rid, {})]
    if not d:
        return ""
    white = sum(x["white_out_share"] for x in d) / len(d)
    clipped = sum(x["clipped_share"] for x in d) / len(d)
    return (f"  \n{white:.0%} of the picture is clipped white and cannot be recovered "
            f"({clipped:.0%} has at least one colour channel clipped).")


st.set_page_config(page_title="CCTV Diagnosis & Enhancement", layout="wide")
st.title("CCTV Stream Diagnosis & Enhancement")
st.caption("v1 skeleton: recorded video only. RTSP comes later.")

up = st.file_uploader("Upload a recorded video", type=["mp4", "avi", "mov", "mkv"])
every = st.sidebar.slider("Diagnose every N frames", 5, 60, 15)
routings = sorted(glob.glob("routing*.yaml"))
routing = st.sidebar.selectbox("Routing table", routings,
                               index=routings.index("routing.yaml") if "routing.yaml" in routings else 0,
                               help="Which problems are checked and fixed. routing.yaml is the product setting.")

if up and st.button("Analyse"):
    tmp = tempfile.mkdtemp()
    src = os.path.join(tmp, up.name)
    with open(src, "wb") as f:
        f.write(up.getbuffer())
    with st.spinner("Diagnosing and correcting..."):
        st.session_state["report"] = process_video(src, os.path.join(tmp, "out"), every, routing_path=routing)
        st.session_state["out_dir"] = os.path.join(tmp, "out")

rep = st.session_state.get("report")
if rep:
    left, right = st.columns(2)

    with left:
        st.subheader("Panel A: Diagnostics")
        view = st.radio("Scores shown", ["Before fix", "After fix", "Both"], horizontal=True)
        rows = []
        for s in rep["samples"]:
            row = {"time_s": s["time_s"]}
            if view in ("Before fix", "Both"):
                row.update({k: v for k, v in s["scores"].items()})
            if view in ("After fix", "Both"):
                row.update({k + " (after)": v for k, v in s["scores_after"].items()})
            rows.append(row)
        st.line_chart(pd.DataFrame(rows).set_index("time_s"))
        m1, m2, m3 = st.columns(3)
        m1.metric("Brightness jump (corrected / original)", rep["stability"]["ratio"],
                  help="Aim for 1.2 or lower. Much higher means the fix makes the picture pulse.")
        m2.metric("ms per frame", rep["speed"]["ms_per_frame"])
        m3.metric("Samples where a fix made another problem worse",
                  sum(1 for s in rep["samples"] if s["regressions"]))
        st.write("**Share of sampled frames where each problem was found**")
        st.dataframe(pd.DataFrame(rep["summary"]), use_container_width=True)
        st.caption("Advice is shown for problems that software cannot fully fix.")
        st.write("**Camera problems software cannot fix** (shown, never corrected)")
        found = [w for w in rep.get("warnings_summary", []) if w["active_share"] > 0]
        for w in found:
            note = WARNING_NOTES.get(w["id"])
            st.warning(f"{w['problem']} found in {w['active_share']:.0%} of samples. Not corrected. "
                       f"Camera fix: {w['advice']}" + clipped_text(rep, w["id"])
                       + (f"  \n_{note}_" if note else ""))
        if not found:
            st.success("None found by the current (experimental) detectors.")

    with right:
        st.subheader("Panel B: Original vs corrected")
        i = st.slider("Sample", 0, len(rep["samples"]) - 1, 0)
        s = rep["samples"][i]
        fdir = os.path.join(st.session_state["out_dir"], "frames")
        c1, c2 = st.columns(2)
        c1.image(os.path.join(fdir, f"orig_{s['frame']:06d}.jpg"), caption="Original")
        c2.image(os.path.join(fdir, f"corr_{s['frame']:06d}.jpg"), caption="Corrected")
        st.write(f"Fixes applied: {s['applied'] or 'none'}  |  skipped (made it worse): {s['skipped'] or 'none'}")
        st.write(f"Warnings at this sample: {s.get('warnings') or 'none'}")
        if rep.get("video_codec") == "h264":
            st.video(rep["corrected_video"])
        else:
            st.caption("This corrected video was not saved as H.264 (ffmpeg missing?), so it may not "
                       "play in the browser. Download it instead.")
        with open(rep["corrected_video"], "rb") as f:
            st.download_button("Download corrected video", f, file_name="corrected.mp4")
