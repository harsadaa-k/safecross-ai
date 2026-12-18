"""Events: the warning log of a run (FR-12), with CSV download."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from app.common import get_config, page_setup  # noqa: E402
from app.components.warning_panel import events_frame  # noqa: E402
from safecross.logging.event_logger import list_event_logs, read_event_log  # noqa: E402

page_setup("Events")
cfg = get_config()

logs = list_event_logs(cfg.settings["logging"].get("output_dir", "outputs"),
                       cfg.settings["logging"].get("events_file_prefix", "events"))
if not logs:
    st.info("No runs yet. Start a video on the Monitor page.")
    st.stop()

choice = st.selectbox("Run", logs, format_func=lambda p: p.stem.replace("events_", ""))
df = pd.DataFrame(read_event_log(choice))
if df.empty:
    st.info("No warnings in this run.")
    st.stop()

active = df[~df["warning_code"].isin(["IDLE", "CLEAR"])]
c1, c2 = st.columns(2)
c1.metric("Warnings issued", len(active))
c2.metric("High-risk warnings", int((active["risk_level"] == "HIGH").sum()))

view = events_frame(df.to_dict("records"))
st.dataframe(view[[c for c in ["video_time_s", "warning_code", "risk_level", "pedestrian_state", "speed_kmh",
                               "distance_m", "reason"] if c in view.columns]],
             hide_index=True, width="stretch")
st.download_button("Download CSV", df.to_csv(index=False).encode(), file_name=choice.stem + ".csv",
                   mime="text/csv")
