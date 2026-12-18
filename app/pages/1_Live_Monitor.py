"""Monitor: run a video or camera through the pipeline (FR-01, FR-11, FR-13, Section 8).

Kept deliberately minimal: pick a video, press Start, read the warning.
Everything else (camera, calibration toggle, ESP32) sits in a collapsed "Options" panel.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import streamlit as st  # noqa: E402

from app.common import ROOT, SAFETY_NOTE, UPLOAD_DIR, get_config, page_setup, sample_videos  # noqa: E402
from app.components.status_cards import status_row, vehicle_summary  # noqa: E402
from app.components.video_panel import show_frame  # noqa: E402
from app.components.warning_panel import events_frame, warning_banner_html  # noqa: E402
from safecross.config import apply_view_profile  # noqa: E402
from safecross.detection.detector import DetectorError, create_detector  # noqa: E402
from safecross.hardware.serial_client import available_ports  # noqa: E402
from safecross.logging.event_logger import flatten_event  # noqa: E402
from safecross.pipeline import SafeCrossPipeline  # noqa: E402
from safecross.video.frame_manager import FrameManager  # noqa: E402
from safecross.video.source import VideoSource, VideoSourceError  # noqa: E402

page_setup("Monitor")
cfg = get_config()
ss = st.session_state
ss.setdefault("running", False)
ss.setdefault("events", [])
ss.setdefault("last_summary", None)

# ---------------- sidebar: the only controls ----------------
with st.sidebar:
    vids = sample_videos()
    names = [str(v.relative_to(ROOT)).replace("\\", "/") for v in vids]
    labels = {n: Path(n).stem.replace("_", " ") for n in names}
    default = str(cfg.video_source)
    source = st.selectbox("Video", names, index=names.index(default) if default in names else 0,
                          format_func=lambda n: labels[n]) if names else None

    with st.expander("Options"):
        up = st.file_uploader("Upload a video", type=["mp4", "avi", "mov", "mkv"])
        if up is not None:
            UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
            dest = UPLOAD_DIR / Path(up.name).name
            if not dest.exists() or dest.stat().st_size != up.size:
                dest.write_bytes(up.getbuffer())
            source = str(dest)
        if st.checkbox("Use a camera instead"):
            source = int(st.number_input("Camera index", 0, 10, 0))
        use_cal = st.checkbox("Use calibration", value=True,
                              help="Off = no km/h or metres are shown")
        hw_cfg = cfg.settings.get("hardware", {})
        hw_on = st.checkbox("Send to ESP32 display", value=bool(hw_cfg.get("enabled", False)))
        port = hw_cfg.get("port", "")
        if hw_on:
            ports = available_ports()
            port = st.selectbox("Port", ports) if ports else st.text_input("Port", port)

    if ss.running:
        if st.button("■ Stop", width="stretch"):
            ss.running = False
            st.rerun()
    elif st.button("▶ Start", type="primary", width="stretch", disabled=source is None):
        ss.running = True
        ss.events = []
        st.rerun()
    st.caption(SAFETY_NOTE)

# ---------------- main area ----------------
banner = st.empty()
video_ph = st.empty()
status_ph = st.container()
with status_ph:
    c1, c2, c3 = st.columns(3)
    ped_ph, risk_ph, veh_ph = c1.empty(), c2.empty(), c3.empty()
reason_ph = st.empty()
history = st.expander("Event history")
events_ph = history.empty()


def render_events():
    df = events_frame(ss.events)
    if df.empty:
        events_ph.caption("No warnings yet.")
    else:
        events_ph.dataframe(df[["video_time_s", "warning_code", "risk_level", "pedestrian_state", "reason"]],
                            hide_index=True, width="stretch")


if not ss.running:
    if ss.last_summary:
        s = ss.last_summary
        video_ph.info(f"Finished `{s['source']}`: {s['events']} warning changes, {s.get('pipeline_fps')} FPS.")
    else:
        video_ph.info("Pick a video in the sidebar and press **Start**.")
    render_events()
    st.stop()

# ---------------- processing loop ----------------
run_cfg = cfg.copy()
apply_view_profile(run_cfg, source)   # zones / calibration / detector recorded for this camera view
if not use_cal:
    run_cfg.calibration = dict(run_cfg.calibration, enabled=False)
run_cfg.settings["hardware"].update(enabled=hw_on, port=port or "")

try:
    vs = VideoSource(source, run_cfg.settings["video"].get("max_read_failures", 30)).open()
except VideoSourceError as exc:
    ss.running = False
    st.error(f"Could not open video: {exc}")
    st.stop()

pipe = None
try:
    fm = FrameManager(vs, run_cfg.settings["video"].get("process_width"), realtime=True, drop_late_frames=True)
    size = fm.output_size
    try:
        with st.spinner("Loading detector..."):
            det = create_detector(run_cfg.settings["detector"], vs.source, size, run_cfg.zones)
    except DetectorError as exc:
        ss.running = False
        st.error(f"Detector unavailable: {exc}")
        st.stop()
    pipe = SafeCrossPipeline(run_cfg, size, det, source_name=vs.name)
    if not pipe.zones.crossing_fully_visible(*size):
        st.warning("The crossing zone doesn't fit this video. Redraw it on the Setup page.")
    for pkt in fm.frames():
        r = pipe.process(pkt.frame, pkt.frame_index, pkt.timestamp_s)
        banner.markdown(warning_banner_html(r), unsafe_allow_html=True)
        if r.annotated_frame is not None:
            show_frame(video_ph, r.annotated_frame)
        ped_html, risk_html = status_row(r)
        ped_ph.markdown(ped_html, unsafe_allow_html=True)
        risk_ph.markdown(risk_html, unsafe_allow_html=True)
        veh_ph.markdown(vehicle_summary(r), unsafe_allow_html=True)
        reason_ph.caption(r.risk.reason)
        if r.warning.event is not None:
            ss.events.insert(0, flatten_event(r.warning.event, vs.name, pipe.simulation))
            render_events()
    summary = pipe.stats.summary()
    summary.update(source=vs.name)
    ss.last_summary = summary
    if vs.disconnected:
        st.error("Camera disconnected. The warning shown is no longer valid.")
finally:
    vs.release()
    if pipe is not None:
        pipe.serial.close()
    ss.running = False
render_events()
