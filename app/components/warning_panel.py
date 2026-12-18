"""Warning banner and event-history table (Section 8)."""
from __future__ import annotations

import html
from typing import Dict, Iterable

import pandas as pd

from safecross.types import FrameResult

from app.common import WARNING_HEX


def warning_banner_html(r: FrameResult) -> str:
    w = r.warning
    col = WARNING_HEX.get(w.code, "#4a5a6a")
    return (f'<div class="sc-banner" style="background:{col}">'
            f'<div class="msg">{html.escape(w.message)}</div>'
            f'<div class="code">{html.escape(w.code)}</div></div>')


EVENT_COLUMNS = ["video_time_s", "warning_code", "previous_code", "risk_level", "scenario", "pedestrian_state",
                 "speed_kmh", "distance_m", "stopping_margin_m", "latency_video_s", "reason", "timestamp"]


def events_frame(events: Iterable[Dict]) -> pd.DataFrame:
    df = pd.DataFrame(list(events))
    if df.empty:
        return df
    cols = [c for c in EVENT_COLUMNS if c in df.columns]
    df = df[cols].copy()
    for c in ("speed_kmh", "distance_m", "stopping_margin_m"):
        if c in df.columns:
            df[c] = df[c].apply(lambda v: round(v, 1) if isinstance(v, (int, float)) else v)
    return df
