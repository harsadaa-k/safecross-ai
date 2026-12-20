"""Setup (FR-04, FR-14): crossing zones and calibration for the camera view.

Risk parameters and detector defaults are edited in config/*.yaml (FR-14 allows
"configuration file or UI"); this page holds only what must be fitted to each camera view.
"""
import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import cv2  # noqa: E402
import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from app.common import ROOT, get_config, page_setup, sample_videos  # noqa: E402
from app.components.video_panel import to_display  # noqa: E402
from safecross.config import CONFIG_DIR, apply_view_profile, save_json  # noqa: E402
from safecross.geometry.calibration import Calibration  # noqa: E402
from safecross.geometry.zones import CrossingZones  # noqa: E402
from safecross.video.source import VideoSourceError, read_first_frame  # noqa: E402
from safecross.visualization.annotator import draw_zones  # noqa: E402

page_setup("Setup")
cfg = get_config()

vids = sample_videos()
names = [str(v.relative_to(ROOT)).replace("\\", "/") for v in vids]
ref = st.selectbox("Camera view", names, format_func=lambda n: Path(n).stem.replace("_", " ")) if names else None
frame = None
if ref:
    try:
        frame = read_first_frame(ref)
    except VideoSourceError as exc:
        st.error(str(exc))
# A video with a camera-view profile (config/views/<video>.yaml) has its own zones and
# calibration; everything else shares the site files.
view = cfg.copy()
profile = apply_view_profile(view, ref) if ref else None
zones_file = view.zones_path if profile else CONFIG_DIR / "crossing_zones.json"
cal_file = view.calibration_path if profile else CONFIG_DIR / "calibration.json"
if profile:
    st.caption(f"This view has its own settings: `{zones_file.relative_to(ROOT).as_posix()}`, "
               f"`{cal_file.relative_to(ROOT).as_posix()}`")
k = Path(ref).stem if ref else "none"   # widget keys per view, so switching views reloads the tables
size = (frame.shape[1], frame.shape[0]) if frame is not None else tuple(view.zones.get("frame_size", (1280, 720)))

tab_z, tab_c = st.tabs(["Crossing zones", "Calibration"])


def poly_df(points):
    return pd.DataFrame([{"x": float(p[0]), "y": float(p[1])} for p in points])


def df_points(df):
    return [[round(float(r.x), 1), round(float(r.y), 1)] for r in df.dropna().itertuples()]


# ---------------------------------------------------------------- zones
with tab_z:
    z = copy.deepcopy(view.zones)
    z.setdefault("waiting_areas", {})
    preview = st.empty()
    with st.expander("Edit zone points (pixels, at foot level)"):
        cross = st.data_editor(poly_df(z["crossing"]), num_rows="dynamic", key=f"z_cross_{k}", hide_index=True)
        st.caption("Crossing ↑ · Waiting areas ↓")
        new_wait = {name: df_points(st.data_editor(poly_df(pts), num_rows="dynamic", key=f"z_w_{name}_{k}",
                                                   hide_index=True))
                    for name, pts in z["waiting_areas"].items()}
        st.caption("Approach lane ↓")
        appr = st.data_editor(poly_df(z.get("approach_area") or []), num_rows="dynamic", key=f"z_appr_{k}",
                              hide_index=True)
    candidate = {"frame_size": list(size), "crossing": df_points(cross), "waiting_areas": new_wait}
    if len(df_points(appr)) >= 3:
        candidate["approach_area"] = df_points(appr)
    try:
        zones = CrossingZones.from_dict(candidate, size)
        ok = True
        if frame is not None:
            img = frame.copy()
            draw_zones(img, zones)
            preview.image(to_display(img), width="stretch")
        if not zones.crossing_fully_visible(*size):
            st.warning("The crossing zone goes outside the frame.")
    except Exception as exc:
        ok = False
        st.error(f"Invalid zones: {exc}")
    c1, c2 = st.columns(2)
    if c1.button("Save zones", type="primary", disabled=not ok, width="stretch"):
        save_json(zones_file, dict(view.zones, **candidate))
        get_config(reload=True)
        st.success("Saved.")
    if not profile and c2.button("Reset", key="z_reset", width="stretch"):
        (CONFIG_DIR / "crossing_zones.json").unlink(missing_ok=True)
        get_config(reload=True)
        st.rerun()

# ---------------------------------------------------------------- calibration
with tab_c:
    c = copy.deepcopy(view.calibration)
    enabled = st.toggle("Calibration on", value=bool(c.get("enabled", False)), key=f"cal_on_{k}",
                        help="Off = speed and distance are not shown")
    preview_c = st.empty()
    with st.expander("Reference points (4 or more road points you measured)"):
        pts = pd.DataFrame([{"image_x": i[0], "image_y": i[1], "ground_X_m": g[0], "ground_Y_m": g[1]}
                            for i, g in zip(c.get("image_points", []), c.get("ground_points", []))])
        if pts.empty:
            pts = pd.DataFrame(columns=["image_x", "image_y", "ground_X_m", "ground_Y_m"], dtype=float)
        e = st.data_editor(pts, num_rows="dynamic", key=f"cal_pts_{k}", hide_index=True).dropna()
        st.caption("How to measure: docs/calibration_guide.md")
    cand = {"enabled": enabled, "method": "homography", "status": c.get("status", "measured"),
            "frame_size": list(size),
            "image_points": e[["image_x", "image_y"]].astype(float).values.tolist(),
            "ground_points": e[["ground_X_m", "ground_Y_m"]].astype(float).values.tolist(),
            "notes": c.get("notes", "")}
    cal = Calibration.from_dict(cand, size)
    if enabled and not cal.valid:
        st.error(cal.describe())
    if enabled and frame is not None and cal.homography is not None:
        img = frame.copy()
        for Y in range(0, 65, 5):  # ground grid: lines should follow the road
            a, b = cal.ground_to_image((-2, Y)), cal.ground_to_image((9, Y))
            cv2.line(img, tuple(map(int, a)), tuple(map(int, b)), (0, 255, 255), 1, cv2.LINE_AA)
            cv2.putText(img, f"{Y} m", (int(b[0]) + 4, int(b[1])), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 255, 255), 1)
        for X in range(-2, 10):
            a, b = cal.ground_to_image((X, 0)), cal.ground_to_image((X, 60))
            cv2.line(img, tuple(map(int, a)), tuple(map(int, b)), (255, 255, 0), 1, cv2.LINE_AA)
        preview_c.image(to_display(img), caption="If the grid follows the road, the calibration is good.",
                        width="stretch")
    c1, c2 = st.columns(2)
    if c1.button("Save calibration", type="primary", disabled=enabled and not cal.valid, width="stretch"):
        save_json(cal_file, cand)
        get_config(reload=True)
        st.success("Saved.")
    if not profile and c2.button("Reset", key="c_reset", width="stretch"):
        (CONFIG_DIR / "calibration.json").unlink(missing_ok=True)
        get_config(reload=True)
        st.rerun()

st.caption("Risk thresholds and detector defaults: config/risk_parameters.yaml and config/settings.yaml. "
           "Output: on-screen virtual rider sign (Monitor page). A physical roadside display is future work.")
