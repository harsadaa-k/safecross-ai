"""Crossing-status, vehicle and risk panels (Section 8)."""
from __future__ import annotations

import html

import pandas as pd

from safecross.types import FrameResult

from app.common import LEVEL_HEX, PED_HEX


def _card(label: str, value: str, colour: str, why: str = "") -> str:
    return (f'<div class="sc-card"><div class="label">{html.escape(label)}</div>'
            f'<div class="value"><span class="sc-pill" style="background:{colour}">{html.escape(value)}</span></div>'
            f'<div class="why">{html.escape(why)}</div></div>')


def crossing_status_html(r: FrameResult) -> str:
    return _card("Crossing status", r.pedestrian.state, PED_HEX.get(r.pedestrian.state, "#666"), r.pedestrian.reason)


def risk_html(r: FrameResult) -> str:
    why = r.risk.reason
    if r.risk.factors:
        why += "  [" + " + ".join(r.risk.factors) + "]"
    return _card(f"Risk level · scenario {r.risk.scenario}", r.risk.level, LEVEL_HEX.get(r.risk.level, "#666"), why)


def system_html(r: FrameResult, detector: str) -> str:
    cal_col = "#3f8f3a" if r.calibration_valid else "#8a5cc4"
    hw = r.hardware_status
    hw_col = {"connected": "#3f8f3a", "disabled": "#4a5a6a"}.get(hw, "#d0312d")
    sim = '<div class="why"><b>SIMULATION</b> - synthetic clip with ground-truth detections</div>' if r.simulation else ""
    return (f'<div class="sc-card"><div class="label">System</div>'
            f'<div class="why"><span class="sc-pill" style="background:{cal_col}">'
            f'{"CALIBRATED" if r.calibration_valid else "UNCALIBRATED"}</span> {html.escape(r.calibration_note)}</div>'
            f'<div class="why"><span class="sc-pill" style="background:{hw_col}">ESP32</span> {html.escape(hw)}</div>'
            f'<div class="why">Detector: {html.escape(detector)}</div>'
            f'<div class="why">Frame {r.frame_index} · t={r.video_time_s:.2f}s · {r.processing_ms:.1f} ms/frame · '
            f'{r.fps:.1f} FPS (pipeline)</div>{sim}</div>')


def vehicle_table(r: FrameResult) -> pd.DataFrame:
    rows = []
    for v in r.vehicles:
        rows.append({
            "track": f"#{v.track_id}",
            "direction": v.direction,
            "speed km/h": round(v.speed_kmh, 1) if v.speed_kmh is not None else "n/a",
            "distance m": round(v.distance_m, 1) if v.distance_m is not None else "n/a",
            "stop dist m": round(v.stopping_distance_m, 1) if v.stopping_distance_m is not None else "n/a",
            "margin m": round(v.stopping_margin_m, 1) if v.stopping_margin_m is not None else "n/a",
            "valid": "yes" if v.measurement_valid else f"no - {v.invalid_reason}",
            "monitored": "yes" if v.in_monitor_area else "no",
        })
    return pd.DataFrame(rows)
