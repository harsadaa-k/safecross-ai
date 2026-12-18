"""Compact status cards for the Monitor page: crossing, risk, nearest rider (Section 8)."""
from __future__ import annotations

import html
from typing import Tuple

from app.common import LEVEL_HEX, PED_HEX
from safecross.types import FrameResult


def _card(label: str, value: str, colour: str, sub: str = "") -> str:
    sub_html = f'<div class="why">{html.escape(sub)}</div>' if sub else ""
    return (f'<div class="sc-card"><div class="label">{html.escape(label)}</div>'
            f'<div class="value"><span class="sc-pill" style="background:{colour}">{html.escape(value)}</span></div>'
            f'{sub_html}</div>')


def status_row(r: FrameResult) -> Tuple[str, str]:
    ped = _card("Crossing", r.pedestrian.state, PED_HEX.get(r.pedestrian.state, "#666"))
    risk = _card("Risk", r.risk.level, LEVEL_HEX.get(r.risk.level, "#666"))
    return ped, risk


def vehicle_summary(r: FrameResult) -> str:
    """The rider that matters most right now: the one the risk engine flagged, else the nearest approaching one."""
    v = r.risk.critical_vehicle or next((x for x in r.vehicles if x.approaching), None)
    if v is None:
        return _card("Rider", "none", "#4a5a6a")
    if v.measurement_valid:
        sub = f"{v.distance_m:.0f} m away"
        if v.stopping_margin_m is not None:
            sub += f" · margin {v.stopping_margin_m:+.0f} m"
        return _card("Rider", f"{v.speed_kmh:.0f} km/h", "#2f6f9f", sub)
    return _card("Rider", "approaching" if v.approaching else v.direction, "#4a5a6a", "speed n/a")
