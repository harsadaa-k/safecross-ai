"""Live Monitor: run a video/camera through the pipeline (FR-01, FR-11, FR-13, Section 8)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import streamlit as st  # noqa: E402

from app.common import ROOT, SAFETY_NOTE, UPLOAD_DIR, get_config, page_setup, sample_videos  # noqa: E402
from app.components.status_cards import crossing_status_html, risk_html, system_html, vehicle_table  # noqa: E402
from app.components.video_panel import show_frame  # noqa: E402
from app.components.warning_panel import events_frame, warning_banner_html  # noqa: E402
from safecross.detection.detector import DetectorError, annotation_path_for, create_detector  # noqa: E402
from safecross.hardware.serial_client import available_ports  # noqa: E402
from safecross.logging.event_logger import flatten_event  # noqa: E402
from safecross.pipeline import SafeCrossPipeline  # noqa: E402
from safecross.video.frame_manager import FrameManager  # noqa: E402
from safecross.video.source import VideoSource, VideoSourceError  # noqa: E402

page_setup("Live monitor")
cfg = get_config()
ss = st.session_state
ss.setdefault("running", False)
ss.setdefault("events", [])
ss.setdefault("last_summary", None)

st.title("🎥 Live Monitor")
st.caption(SAFETY_NOTE)

# ---------------- controls ----------------
with st.sidebar:
    st.header("Controls")
    mode = st.radio("Video source", ["Video file", "Upload a video", "Camera"], horizontal=False)
    source = None
    if mode == "Video file":
        vids = sample_videos()
        if not vids:
            st.error("No videos found. Run `python scripts/generate_sample_videos.py` or upload one.")
        else:
            default = str(cfg.video_source)
            names = [str(v.relative_to(ROOT)).replace("\\", "/") for v in vids]
            idx = names.index(default) if default in names else 0
            choice = st.selectbox("File", names, index=idx)
            source = choice
            if annotation_path_for(choice).exists():
                st.caption("🧪 Synthetic scenario with ground truth: `auto` uses SIMULATION replay detections.")
    elif mode == "Upload a video":
        up = st.file_uploader("Video (mp4/avi/mov/mkv) - use footage you have rights to", type=["mp4", "avi", "mov", "mkv"])
        if up is not None:
            UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
            dest = UPLOAD_DIR / Path(up.name).name
            if not dest.exists() or dest.stat().st_size != up.size:
                dest.write_bytes(up.getbuffer())
            source = str(dest)
            st.caption(f"Saved to `{dest.relative_to(ROOT)}` (git-ignored). Draw zones for this view in Settings.")
    else:
        source = int(st.number_input("Camera index", min_value=0, max_value=10, value=0, step=1))

    det_types = ["auto", "yolo", "annotation"]
    det_type = st.selectbox("Detector", det_types, index=det_types.index(cfg.settings["detector"].get("type", "auto")),
                            help="auto = replay ground truth for synthetic clips, YOLO otherwise")
    realtime = st.checkbox("Real-time playback (files)", value=True)
    drop_late = st.checkbox("Drop late frames to keep real time", value=True,
                            help="Useful when YOLO on CPU is slower than the video frame rate")
    use_cal = st.checkbox("Use calibration (speed/distance)", value=bool(cfg.calibration.get("enabled", False)),
                          help="Untick to see uncalibrated behaviour (T-10): no km/h or metres are shown")
    st.divider()
    st.subheader("ESP32 display (optional)")
    hw_cfg = cfg.settings.get("hardware", {})
    hw_on = st.checkbox("Send warnings over serial", value=bool(hw_cfg.get("enabled", False)))
    ports = available_ports()
    port_opts = ports + ["(enter manually)"]
    port_sel = st.selectbox("Serial port", port_opts,
                            index=port_opts.index(hw_cfg.get("port")) if hw_cfg.get("port") in port_opts else 0,
                            disabled=not hw_on)
    port = st.text_input("Port name", value=hw_cfg.get("port", "COM3"), disabled=not hw_on) \
        if port_sel == "(enter manually)" else port_sel
    st.divider()
    b1, b2 = st.columns(2)
    if b1.button("▶ Start", type="primary", disabled=source is None, width="stretch"):
        ss.running = True
        ss.events = []
    if b2.button("■ Stop", width="stretch"):
        ss.running = False

# ---------------- layout ----------------
banner = st.empty()
left, right = st.columns([3, 2])
with left:
    video_ph = st.empty()
    progress_ph = st.empty()
with right:
    status_ph = st.empty()
    risk_ph = st.empty()
    st.markdown("**Vehicles (two-wheelers)**")
    veh_ph = st.empty()
    system_ph = st.empty()
st.subheader("Event history")
events_ph = st.empty()


def render_events():
    df = events_frame(ss.events)
    if df.empty:
        events_ph.info("No warning-state changes yet.")
    else:
        events_ph.dataframe(df, hide_index=True, width="stretch", height=260)


def render_result(r, detector_desc):
    banner.markdown(warning_banner_html(r), unsafe_allow_html=True)
    if r.annotated_frame is not None:
        show_frame(video_ph, r.annotated_frame)
    status_ph.markdown(crossing_status_html(r), unsafe_allow_html=True)
    risk_ph.markdown(risk_html(r), unsafe_allow_html=True)
    vt = vehicle_table(r)
    if vt.empty:
        veh_ph.caption("No motorcycle tracks.")
    else:
        veh_ph.dataframe(vt, hide_index=True, width="stretch")
    system_ph.markdown(system_html(r, detector_desc), unsafe_allow_html=True)


if not ss.running:
    render_events()
    if ss.last_summary:
        s = ss.last_summary
        video_ph.info(f"Last run: {s['frames']} frames from `{s['source']}` · {s['events']} events · pipeline "
                      f"{s.get('pipeline_fps')} FPS · mean warning latency {s.get('mean_latency_video_s')} s (video time)"
                      + (f" · {s.get('dropped', 0)} frames dropped for real time" if s.get("dropped") else "")
                      + f". Log: `{s.get('log_file')}`")
    else:
        video_ph.info("Choose a source in the sidebar and press **Start**.")
    st.stop()

# ---------------- processing loop ----------------
run_cfg = cfg.copy()
run_cfg.settings["detector"]["type"] = det_type
if not use_cal:
    run_cfg.calibration = dict(run_cfg.calibration, enabled=False)
run_cfg.settings["hardware"].update(enabled=hw_on, port=port or "")

try:
    vs = VideoSource(source, run_cfg.settings["video"].get("max_read_failures", 30)).open()
except VideoSourceError as exc:
    ss.running = False
    st.error(f"Could not open video source: {exc}")
    st.stop()

pipe = None
try:
    fm = FrameManager(vs, run_cfg.settings["video"].get("process_width"), realtime, drop_late_frames=drop_late)
    size = fm.output_size
    try:
        with st.spinner("Loading detector..."):
            det = create_detector(run_cfg.settings["detector"], vs.source, size)
    except DetectorError as exc:
        ss.running = False
        st.error(f"Detector unavailable: {exc}")
        st.stop()
    pipe = SafeCrossPipeline(run_cfg, size, det, source_name=vs.name)
    if not pipe.zones.crossing_fully_visible(*size):
        st.warning("The configured crossing polygon is not fully inside this video frame. Pedestrian state will be "
                   "UNKNOWN. Redraw the zones for this camera view on the Settings page.")
    desc = det.describe()
    total = vs.frame_count
    for pkt in fm.frames():
        r = pipe.process(pkt.frame, pkt.frame_index, pkt.timestamp_s)
        if r.warning.event is not None:
            ss.events.insert(0, flatten_event(r.warning.event, vs.name, pipe.simulation))
            render_events()
        render_result(r, desc)
        if total:
            progress_ph.progress(min(1.0, (pkt.frame_index + 1) / total),
                                 text=f"{vs.name} · t={pkt.timestamp_s:.1f}s · frame {pkt.frame_index + 1}/{total}")
    summary = pipe.stats.summary()
    summary.update(source=vs.name, log_file=str(pipe.logger.jsonl_path), dropped=fm.dropped)
    ss.last_summary = summary
    if vs.disconnected:
        st.error("Camera disconnected: no frames received. Processing stopped. The warning state is no longer valid.")
    else:
        st.success(f"End of video. {summary['frames']} frames, {summary['events']} warning events, pipeline "
                   f"{summary['pipeline_fps']} FPS. Log saved to `{summary['log_file']}`.")
finally:
    vs.release()
    if pipe is not None:
        pipe.serial.close()
    ss.running = False
render_events()
