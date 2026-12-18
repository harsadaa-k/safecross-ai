"""SafeCross AI dashboard entry point.

    streamlit run app/main.py

Pages: Home, Live Monitor, Events & results, Settings. This file holds only start-up and
navigation; detection, risk and warning logic live in the ``safecross`` package.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import streamlit as st  # noqa: E402

from app.common import SAFETY_NOTE, get_config, page_setup, sample_videos  # noqa: E402
from safecross.config import resolve_path  # noqa: E402
from safecross.geometry.calibration import Calibration  # noqa: E402
from safecross.hardware.serial_client import available_ports  # noqa: E402

LIVE = "pages/1_Live_Monitor.py"
EVENTS = "pages/2_Events.py"
SETTINGS = "pages/3_Settings.py"


def home() -> None:
    page_setup("Home")
    cfg = get_config(reload=True)

    st.title("🚸 SafeCross AI")
    st.caption("AI-powered adaptive pedestrian-crossing and two-wheeler safety prototype · Road Safety Innovation "
               "Challenge & Hackathon 2027 · Theme: Protecting Two-Wheeler Riders and Pedestrians")
    st.warning(SAFETY_NOTE, icon="⚠️")

    c1, c2, c3 = st.columns(3)
    with c1:
        st.page_link(LIVE, label="Live Monitor", icon="🎥")
        st.caption("Run a video or camera through the pipeline and watch the warnings and the reasons for them.")
    with c2:
        st.page_link(EVENTS, label="Events & results", icon="📋")
        st.caption("Event logs, warning latency and the measured test results.")
    with c3:
        st.page_link(SETTINGS, label="Settings", icon="⚙️")
        st.caption("Crossing zones, calibration, risk parameters, detector and serial port.")

    st.subheader("How it works")
    st.code("VIDEO (file / USB camera) -> Detector (YOLO: person + motorcycle) -> Tracker (temporary IDs)\n"
            "   -> Pedestrian state (WAITING / ENTERING / CROSSING / EXITING / CLEAR / UNKNOWN)\n"
            "   -> Vehicle motion (direction, speed, distance - only when calibrated)\n"
            "   -> Risk engine (d_stop = v*t_r + v^2/2a, margin = distance - d_stop - buffer)\n"
            "   -> Warning state manager (persistence / hysteresis) -> Dashboard + event log -> optional ESP32",
            language="text")

    st.subheader("System status")
    cal = Calibration.from_dict(cfg.calibration, tuple(cfg.calibration.get("frame_size") or (1280, 720)))
    model = resolve_path(cfg.settings["detector"].get("model", "models/yolov8n.pt"))
    vids = sample_videos()
    ports = available_ports()
    s1, s2, s3, s4 = st.columns(4)
    s1.metric("Calibration", "valid" if cal.valid else "not available", help=cal.describe())
    s2.metric("Detector weights", "present" if model.exists() else "auto-download", help=str(model))
    s3.metric("Videos available", len(vids), help="data/sample_videos and outputs/uploads")
    s4.metric("Serial ports", len(ports), help=", ".join(ports) or "none found")
    st.caption(f"Zones: `{cfg.zones_path.name}` · Calibration: `{cfg.calibration_path.name}` ({cal.describe()}) · "
               f"Risk parameters: `{cfg.risk_path.name}`")
    if not vids:
        st.info("No sample videos yet. Generate the synthetic scenarios with "
                "`python scripts/generate_sample_videos.py`.")

    st.subheader("Scenarios demonstrated")
    st.markdown("""
| Scenario | Situation | Warning |
|---|---|---|
| **S1** | Pedestrian waiting, rider approaching with elevated risk | `ADVANCE_CAUTION`: PEDESTRIAN AHEAD - SLOW DOWN |
| **S2** | Pedestrian in the crossing, rider approaching | `CROSSING_OCCUPIED`: PEDESTRIAN CROSSING - SLOW / STOP SAFELY (HIGH) |
| **S3** | Crossing empty, rider above the configured speed criterion | `SPEED_CAUTION`: REDUCE SPEED - CROSSING AHEAD |
| **S4** | Event over, clear state confirmed | `CLEAR`: CROSSING CLEAR, then back to monitoring |
| - | Detection / calibration unreliable | `UNCERTAIN`: CAUTION - CHECK ROAD AHEAD |

"Crossing clear" means only that the camera currently sees no pedestrian in the configured zone.
It is never a "safe to cross" signal.
""")


st.navigation([
    st.Page(home, title="Home", icon="🚸", default=True),
    st.Page(LIVE, title="Live Monitor", icon="🎥"),
    st.Page(EVENTS, title="Events & results", icon="📋"),
    st.Page(SETTINGS, title="Settings", icon="⚙️"),
]).run()
