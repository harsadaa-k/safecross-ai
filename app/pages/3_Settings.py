"""Settings (FR-04, FR-14): crossing zones, calibration, risk parameters, video/detector/serial."""
import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import cv2  # noqa: E402
import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from app.common import ROOT, get_config, page_setup, sample_videos  # noqa: E402
from app.components.video_panel import to_display  # noqa: E402
from safecross.config import CONFIG_DIR, local_override_path, save_json, save_yaml  # noqa: E402
from safecross.geometry.calibration import Calibration  # noqa: E402
from safecross.geometry.zones import CrossingZones  # noqa: E402
from safecross.hardware.serial_client import available_ports  # noqa: E402
from safecross.risk.stopping_distance import StoppingModel  # noqa: E402
from safecross.video.source import VideoSourceError, read_first_frame  # noqa: E402
from safecross.visualization.annotator import draw_zones  # noqa: E402

page_setup("Settings")
cfg = get_config()
st.title("⚙️ Settings")
st.caption("Changes are saved to site-specific files (`config/crossing_zones.json`, `config/calibration.json`, "
           "`config/*.local.yaml`), which are git-ignored. The documented defaults stay untouched.")

# Reference frame for drawing zones / checking calibration
vids = sample_videos()
names = [str(v.relative_to(ROOT)).replace("\\", "/") for v in vids]
ref = st.selectbox("Reference video (first frame is used for previews)", names or ["(none)"])
frame = None
if names:
    try:
        frame = read_first_frame(ref)
    except VideoSourceError as exc:
        st.error(str(exc))
size = (frame.shape[1], frame.shape[0]) if frame is not None else tuple(cfg.zones.get("frame_size", (1280, 720)))

tab_z, tab_c, tab_r, tab_s = st.tabs(["Crossing zones", "Calibration", "Risk parameters", "Video, detector & serial"])


def poly_df(points):
    return pd.DataFrame([{"x": float(p[0]), "y": float(p[1])} for p in points])


def df_points(df):
    d = df.dropna()
    return [[round(float(r.x), 1), round(float(r.y), 1)] for r in d.itertuples()]


# ---------------------------------------------------------------- zones
with tab_z:
    st.markdown("Polygons are in **pixels of the processed frame**. Use foot positions (where people and wheels touch "
                "the road). *Crossing* = the zebra area, *waiting areas* = kerb space next to it, *approach area* = "
                "the road upstream where riders are monitored.")
    z = copy.deepcopy(cfg.zones)
    z.setdefault("waiting_areas", {})
    cols = st.columns(2)
    with cols[0]:
        st.markdown("**Crossing polygon**")
        cross = st.data_editor(poly_df(z["crossing"]), num_rows="dynamic", key="z_cross", hide_index=True)
        new_wait = {}
        for name, pts in z["waiting_areas"].items():
            st.markdown(f"**Waiting area `{name}`**")
            new_wait[name] = df_points(st.data_editor(poly_df(pts), num_rows="dynamic", key=f"z_w_{name}",
                                                      hide_index=True))
        st.markdown("**Approach area** (optional)")
        appr = st.data_editor(poly_df(z.get("approach_area") or []), num_rows="dynamic", key="z_appr",
                              hide_index=True)
    candidate = {"frame_size": list(size), "crossing": df_points(cross), "waiting_areas": new_wait}
    if len(df_points(appr)) >= 3:
        candidate["approach_area"] = df_points(appr)
    with cols[1]:
        try:
            zones = CrossingZones.from_dict(candidate, size)
            if frame is not None:
                img = frame.copy()
                draw_zones(img, zones)
                for zz in zones.all_zones():
                    for i, p in enumerate(zz.polygon):
                        cv2.circle(img, (int(p[0]), int(p[1])), 5, (0, 0, 255), -1)
                        cv2.putText(img, str(i), (int(p[0]) + 6, int(p[1]) - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                                    (0, 0, 255), 1)
                st.image(to_display(img), caption="Preview: red dots are polygon vertices", width="stretch")
            if not zones.crossing_fully_visible(*size):
                st.warning("Crossing polygon extends outside the frame. The system will never report CLEAR.")
            ok = True
        except Exception as exc:
            st.error(f"Invalid zones: {exc}")
            ok = False
        c1, c2 = st.columns(2)
        if c1.button("💾 Save zones", type="primary", disabled=not ok):
            p = save_json(CONFIG_DIR / "crossing_zones.json", candidate)
            get_config(reload=True)
            st.success(f"Saved {p.relative_to(ROOT)}")
        if c2.button("Reset to example"):
            (CONFIG_DIR / "crossing_zones.json").unlink(missing_ok=True)
            get_config(reload=True)
            st.rerun()

# ---------------------------------------------------------------- calibration
with tab_c:
    st.markdown("Mark **at least 4 points on the road surface** that you can measure on site (e.g. kerb corners of "
                "the crossing and points 20-40 m upstream). Enter their pixel positions (image x/y) and measured "
                "ground positions in metres (X across the road, Y along it). Keep the camera fixed after calibrating. "
                "See `docs/calibration_guide.md`.")
    c = copy.deepcopy(cfg.calibration)
    enabled = st.toggle("Calibration enabled", value=bool(c.get("enabled", False)))
    statuses = ["measured", "approximate", "synthetic"]
    status = st.selectbox("Calibration status", statuses, index=statuses.index(c.get("status", "measured"))
                          if c.get("status") in statuses else 0)
    pts = pd.DataFrame([{"image_x": i[0], "image_y": i[1], "ground_X_m": g[0], "ground_Y_m": g[1]}
                        for i, g in zip(c.get("image_points", []), c.get("ground_points", []))])
    if pts.empty:
        pts = pd.DataFrame(columns=["image_x", "image_y", "ground_X_m", "ground_Y_m"], dtype=float)
    edited = st.data_editor(pts, num_rows="dynamic", key="cal_pts", hide_index=True)
    e = edited.dropna()
    cand = {"enabled": enabled, "method": "homography", "status": status, "frame_size": list(size),
            "image_points": e[["image_x", "image_y"]].astype(float).values.tolist(),
            "ground_points": e[["ground_X_m", "ground_Y_m"]].astype(float).values.tolist(),
            "notes": c.get("notes", "")}
    cal = Calibration.from_dict(cand, size)
    if enabled:
        (st.success if cal.valid else st.error)(cal.describe())
    else:
        st.info("Calibration disabled: speed and distance will show as unavailable and speed warnings are disabled.")
    if frame is not None and cal.homography is not None:
        img = frame.copy()
        # Project a ground grid (every 5 m along, 1 m across) to check the calibration visually.
        for Y in range(0, 65, 5):
            a, b = cal.ground_to_image((-2, Y)), cal.ground_to_image((9, Y))
            cv2.line(img, tuple(map(int, a)), tuple(map(int, b)), (0, 255, 255), 1, cv2.LINE_AA)
            cv2.putText(img, f"{Y} m", (int(b[0]) + 4, int(b[1])), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 255, 255), 1)
        for X in range(-2, 10):
            a, b = cal.ground_to_image((X, 0)), cal.ground_to_image((X, 60))
            cv2.line(img, tuple(map(int, a)), tuple(map(int, b)), (255, 255, 0), 1, cv2.LINE_AA)
        for p in cand["image_points"]:
            cv2.circle(img, (int(p[0]), int(p[1])), 6, (0, 0, 255), -1)
        st.image(to_display(img), caption="Projected ground grid: lines should follow the road if calibration is good",
                 width="stretch")
    c1, c2 = st.columns(2)
    if c1.button("💾 Save calibration", type="primary", disabled=enabled and not cal.valid):
        p = save_json(CONFIG_DIR / "calibration.json", cand)
        get_config(reload=True)
        st.success(f"Saved {p.relative_to(ROOT)}")
    if c2.button("Reset calibration to example"):
        (CONFIG_DIR / "calibration.json").unlink(missing_ok=True)
        get_config(reload=True)
        st.rerun()

# ---------------------------------------------------------------- risk parameters
with tab_r:
    st.warning("These are configurable prototype assumptions, not certified road-safety limits. Calibrate and test "
               "them for your site and document the values you use.")
    r = copy.deepcopy(cfg.risk)
    sm, th, ws, ps = r["stopping_model"], r["thresholds"], r["warning_state"], r["pedestrian_state"]
    a, b, c = st.columns(3)
    with a:
        st.markdown("**Stopping model**")
        sm["reaction_time_s"] = st.number_input("Reaction time (s)", 0.3, 4.0, float(sm["reaction_time_s"]), 0.1)
        sm["deceleration_mps2"] = st.number_input("Braking deceleration (m/s²)", 1.0, 9.0,
                                                  float(sm["deceleration_mps2"]), 0.1)
        sm["road_condition_factor"] = st.number_input("Road condition factor (1 dry, <1 wet)", 0.2, 1.0,
                                                      float(sm["road_condition_factor"]), 0.05)
        sm["safety_buffer_m"] = st.number_input("Safety buffer (m)", 0.0, 20.0, float(sm["safety_buffer_m"]), 0.5)
        sm["uncertainty_fraction"] = st.number_input("Uncertainty (fraction of distance)", 0.0, 0.5,
                                                     float(sm["uncertainty_fraction"]), 0.01)
    with b:
        st.markdown("**Thresholds**")
        th["speed_caution_kmh"] = st.number_input("Speed caution (km/h)", 5.0, 120.0, float(th["speed_caution_kmh"]), 1.0)
        th["caution_margin_m"] = st.number_input("Caution margin (m)", -20.0, 50.0, float(th["caution_margin_m"]), 0.5)
        th["high_margin_m"] = st.number_input("High-risk margin (m)", -20.0, 50.0, float(th["high_margin_m"]), 0.5)
        th["monitor_distance_m"] = st.number_input("Monitor distance (m)", 5.0, 200.0, float(th["monitor_distance_m"]), 1.0)
        r["policy"]["presence_caution_when_uncertain"] = st.checkbox(
            "Presence-based caution when uncalibrated", value=bool(r["policy"]["presence_caution_when_uncertain"]))
    with c:
        st.markdown("**Persistence**")
        ws["raise_confirm_frames"] = int(st.number_input("Frames to escalate", 1, 30, int(ws["raise_confirm_frames"])))
        ws["clear_confirm_s"] = st.number_input("Clear confirmation (s)", 0.0, 10.0, float(ws["clear_confirm_s"]), 0.1)
        ws["min_hold_s"] = st.number_input("Minimum hold (s)", 0.0, 10.0, float(ws["min_hold_s"]), 0.1)
        ps["confirm_frames"] = int(st.number_input("Zone confirmation frames", 1, 30, int(ps["confirm_frames"])))
        ps["occlusion_hold_s"] = st.number_input("Occlusion hold (s)", 0.0, 10.0, float(ps["occlusion_hold_s"]), 0.1)
    model = StoppingModel.from_config(sm)
    st.markdown(f"**Estimated stopping distance under these assumptions** ({model.describe()})")
    st.dataframe(pd.DataFrame([{"speed km/h": v, "stopping distance m": round(model.stopping_distance(v / 3.6), 1),
                                "+ buffer m": round(model.stopping_distance(v / 3.6) + model.safety_buffer_m, 1)}
                               for v in (20, 30, 40, 50, 60)]), hide_index=True)
    c1, c2 = st.columns(2)
    if c1.button("💾 Save risk parameters", type="primary"):
        p = save_yaml(local_override_path(cfg.risk_path), r)
        get_config(reload=True)
        st.success(f"Saved {p.relative_to(ROOT)}")
    if c2.button("Reset risk parameters to defaults"):
        local_override_path(cfg.risk_path).unlink(missing_ok=True)
        get_config(reload=True)
        st.rerun()

# ---------------------------------------------------------------- video / detector / serial
with tab_s:
    s = copy.deepcopy(cfg.settings)
    a, b = st.columns(2)
    with a:
        st.markdown("**Video & detector**")
        src = st.text_input("Default video source (path or camera index)", str(s["video"]["source"]))
        s["video"]["source"] = int(src) if src.strip().isdigit() else src
        pw = st.number_input("Process width (0 = native)", 0, 3840, int(s["video"].get("process_width") or 0), 160)
        s["video"]["process_width"] = int(pw) or None
        s["detector"]["model"] = st.text_input("YOLO weights", s["detector"]["model"])
        s["detector"]["confidence"] = st.slider("Detection confidence threshold", 0.05, 0.95,
                                                float(s["detector"]["confidence"]), 0.05)
        s["detector"]["device"] = st.text_input("Inference device", s["detector"].get("device", "cpu"))
        bicycles = st.checkbox("Also treat bicycles as two-wheelers",
                               value="bicycle" in s["detector"].get("class_map", {}))
        cm = {"person": "person", "motorcycle": "motorcycle"}
        if bicycles:
            cm["bicycle"] = "motorcycle"
        s["detector"]["class_map"] = cm
    with b:
        st.markdown("**ESP32 serial**")
        s["hardware"]["enabled"] = st.checkbox("Enable hardware output by default", bool(s["hardware"]["enabled"]))
        ports = available_ports()
        st.caption(f"Detected ports: {', '.join(ports) or 'none'}")
        s["hardware"]["port"] = st.text_input("Port", s["hardware"]["port"])
        s["hardware"]["baudrate"] = int(st.selectbox("Baud rate", [9600, 57600, 115200, 230400],
                                                     index=[9600, 57600, 115200, 230400].index(
                                                         int(s["hardware"]["baudrate"]))))
        st.markdown("**Camera-motion check**")
        s["camera_motion"]["enabled"] = st.checkbox("Invalidate calibration if the camera moves",
                                                    bool(s["camera_motion"]["enabled"]))
        s["camera_motion"]["max_shift_px"] = st.number_input("Max image shift (px)", 1.0, 100.0,
                                                             float(s["camera_motion"]["max_shift_px"]), 1.0)
    c1, c2 = st.columns(2)
    if c1.button("💾 Save settings", type="primary"):
        p = save_yaml(local_override_path(CONFIG_DIR / "settings.yaml"), s)
        get_config(reload=True)
        st.success(f"Saved {p.relative_to(ROOT)}")
    if c2.button("Reset settings to defaults"):
        local_override_path(CONFIG_DIR / "settings.yaml").unlink(missing_ok=True)
        get_config(reload=True)
        st.rerun()
