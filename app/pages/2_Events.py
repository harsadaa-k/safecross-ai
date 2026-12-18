"""Events & results: event logs (FR-12), warning latency and measured test results (Section 13)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from app.common import ROOT, get_config, page_setup  # noqa: E402
from app.components.warning_panel import events_frame  # noqa: E402
from safecross.logging.event_logger import list_event_logs, read_event_log  # noqa: E402

page_setup("Events")
cfg = get_config()
st.title("📋 Events & results")

tab_log, tab_results = st.tabs(["Event logs", "Measured test results"])

with tab_log:
    logs = list_event_logs(cfg.settings["logging"].get("output_dir", "outputs"),
                           cfg.settings["logging"].get("events_file_prefix", "events"))
    if not logs:
        st.info("No event logs yet. Run a video on the Live Monitor page or `python scripts/run_headless.py`.")
    else:
        choice = st.selectbox("Log file", logs, format_func=lambda p: f"{p.name}  ({p.stat().st_size // 1024} KB)")
        rows = read_event_log(choice)
        df = pd.DataFrame(rows)
        if df.empty:
            st.info("This log is empty.")
        else:
            srcs = sorted(df["source"].dropna().unique()) if "source" in df else []
            c1, c2, c3 = st.columns(3)
            sel_src = c1.multiselect("Source", srcs, default=srcs)
            codes = sorted(df["warning_code"].unique())
            sel_code = c2.multiselect("Warning code", codes, default=codes)
            levels = sorted(df["risk_level"].unique())
            sel_lvl = c3.multiselect("Risk level", levels, default=levels)
            f = df[df["warning_code"].isin(sel_code) & df["risk_level"].isin(sel_lvl)]
            if srcs:
                f = f[f["source"].isin(sel_src)]
            if "simulation" in f and f["simulation"].any():
                st.caption("🧪 Rows marked simulation=True come from synthetic clips with ground-truth detections.")
            active = f[~f["warning_code"].isin(["IDLE", "CLEAR"])]
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("State changes", len(f))
            m2.metric("Active warnings issued", len(active))
            m3.metric("HIGH-risk events", int((f["risk_level"] == "HIGH").sum()))
            lat = active["latency_video_s"].dropna() if "latency_video_s" in active else pd.Series(dtype=float)
            m4.metric("Mean warning latency", f"{lat.mean():.2f} s" if len(lat) else "n/a",
                      help="First frame meeting the trigger condition -> warning issued (video time)")
            st.dataframe(events_frame(f.to_dict("records")), hide_index=True, width="stretch")
            if len(active):
                st.bar_chart(active["warning_code"].value_counts(), x_label="warning code", y_label="count")
            st.download_button("Download CSV", f.to_csv(index=False).encode(), file_name=choice.stem + ".csv",
                               mime="text/csv")

with tab_results:
    res_path = ROOT / "outputs" / "evaluation" / "results.json"
    st.caption("Produced by `python scripts/evaluate.py` (synthetic scenarios with ground-truth detections). These "
               "numbers verify the software logic. They are not real-world detection accuracy.")
    if not res_path.exists():
        st.info("No results yet. Run `python scripts/evaluate.py`.")
    else:
        res = json.loads(res_path.read_text())
        env = res.get("environment", {})
        st.caption(f"Run {env.get('date')} · Python {env.get('python')} · {env.get('platform')}")
        rows = []
        for s in res["scenarios"]:
            rows.append({
                "scenario": s["title"], "result": "PASS" if s["passed"] else "FAIL",
                "warnings": " > ".join(s["warning_sequence"]),
                "missed": ", ".join(s["missed_warnings"]) or "0", "false": ", ".join(s["false_warnings"]) or "0",
                "speed MAE km/h": s["speed_error_kmh"]["mae"], "distance MAE m": s["distance_error_m"]["mae"],
                "ped-state agreement": s["pedestrian_state"]["frame_agreement"],
                "latency s": ", ".join(str(x) for x in s["warning_latency_video_s"]),
                "pipeline FPS": s["pipeline_fps"],
            })
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
        st.markdown("**Robustness checks**")
        st.dataframe(pd.DataFrame([{"check": k, "result": "PASS" if v["passed"] else "FAIL",
                                    "details": json.dumps({kk: vv for kk, vv in v.items() if kk != "passed"})[:250]}
                                   for k, v in res["robustness"].items()]), hide_index=True, width="stretch")
        if res.get("yolo"):
            st.markdown(f"**Detector check (T-02):** {res['yolo']}")
        md = ROOT / "docs" / "test_results.md"
        if md.exists():
            with st.expander("docs/test_results.md"):
                st.markdown(md.read_text(encoding="utf-8"))
