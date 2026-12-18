"""Shared helpers for the Streamlit pages (UI only - no detection or risk logic here)."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import List

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

from safecross.config import AppConfig, load_config  # noqa: E402

SAMPLE_DIR = ROOT / "data" / "sample_videos"
UPLOAD_DIR = ROOT / "outputs" / "uploads"

SAFETY_NOTE = ("SafeCross AI is an experimental warning aid. It is not a certified traffic signal, "
               "does not guarantee collision prevention, and must not be connected to public-road signals.")

CSS = """
<style>
.sc-banner {border-radius: 10px; padding: 14px 18px; margin-bottom: 8px; color: #fff;}
.sc-banner .code {font-size: 0.8rem; letter-spacing: .08em; opacity: .9;}
.sc-banner .msg {font-size: 1.45rem; font-weight: 700; line-height: 1.25;}
.sc-banner .meta {font-size: 0.8rem; opacity: .9; margin-top: 4px;}
.sc-card {border: 1px solid rgba(128,128,128,.35); border-radius: 10px; padding: 10px 14px; margin-bottom: 8px;}
.sc-card .label {font-size: .72rem; text-transform: uppercase; letter-spacing: .08em; opacity: .7;}
.sc-card .value {font-size: 1.25rem; font-weight: 700;}
.sc-card .why {font-size: .85rem; opacity: .9;}
.sc-pill {display:inline-block; padding: 2px 10px; border-radius: 999px; color: #fff; font-weight: 700; font-size: .85rem;}
</style>
"""

LEVEL_HEX = {"NORMAL": "#3f8f3a", "CAUTION": "#e08a00", "HIGH": "#d0312d", "UNCERTAIN": "#8a5cc4"}
WARNING_HEX = {"IDLE": "#4a5a6a", "CLEAR": "#2f6f9f", "UNCERTAIN": "#8a5cc4", "ADVANCE_CAUTION": "#e08a00",
               "SPEED_CAUTION": "#e08a00", "CROSSING_OCCUPIED": "#d0312d"}
PED_HEX = {"WAITING": "#e0a800", "ENTERING": "#e06a00", "CROSSING": "#d0312d", "EXITING": "#2f8fbf",
           "CLEAR": "#3f8f3a", "UNKNOWN": "#8a5cc4"}


def page_setup(title: str, icon: str = "🚸") -> None:
    st.set_page_config(page_title=f"SafeCross AI · {title}", page_icon=icon, layout="wide")
    st.markdown(CSS, unsafe_allow_html=True)


def get_config(reload: bool = False) -> AppConfig:
    if reload or "config" not in st.session_state:
        st.session_state["config"] = load_config()
    return st.session_state["config"]


def sample_videos() -> List[Path]:
    return sorted(SAMPLE_DIR.rglob("*.mp4")) + sorted(UPLOAD_DIR.glob("*.*")) if SAMPLE_DIR.exists() else []
