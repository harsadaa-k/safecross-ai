"""SafeCross AI dashboard entry point.

    streamlit run app/main.py

Three pages: Monitor (default), Events, Setup. This file holds only start-up and navigation;
detection, risk and warning logic live in the ``safecross`` package.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import streamlit as st  # noqa: E402

st.navigation([
    st.Page("pages/1_Live_Monitor.py", title="Monitor", icon="🎥", default=True),
    st.Page("pages/2_Events.py", title="Events", icon="📋"),
    st.Page("pages/3_Settings.py", title="Setup", icon="⚙️"),
]).run()
