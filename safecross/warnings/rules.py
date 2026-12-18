"""Warning code table (Section 7).

Rules that keep messages safe:
* No green "safe to cross" message: CLEAR only means the camera currently sees
  no pedestrian in the configured crossing zone.
* Messages are rider-facing; nothing instructs a pedestrian to run, reverse or
  make a sudden manoeuvre.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict


@dataclass(frozen=True)
class WarningRule:
    code: str
    priority: str          # Low / Medium / High
    rank: int              # used for escalation / de-escalation ordering
    message: str
    short_message: str     # for the small OLED
    trigger: str
    buzzer: bool = False


WARNING_RULES: Dict[str, WarningRule] = {
    "IDLE": WarningRule("IDLE", "Low", 0, "CROSSING MONITORING", "MONITORING", "No active risk event"),
    "CLEAR": WarningRule("CLEAR", "Low", 0, "CROSSING CLEAR", "CROSSING CLEAR",
                         "Previously active event ended and clear state confirmed"),
    "UNCERTAIN": WarningRule("UNCERTAIN", "Medium", 1, "CAUTION - CHECK ROAD AHEAD", "CAUTION CHECK ROAD",
                             "Detection/tracking/calibration unreliable"),
    "ADVANCE_CAUTION": WarningRule("ADVANCE_CAUTION", "Medium", 2, "PEDESTRIAN AHEAD - SLOW DOWN",
                                   "PEDESTRIAN AHEAD SLOW DOWN",
                                   "Pedestrian waiting and elevated vehicle approach risk"),
    "SPEED_CAUTION": WarningRule("SPEED_CAUTION", "Medium", 2, "REDUCE SPEED - CROSSING AHEAD", "REDUCE SPEED",
                                 "Approach speed exceeds configured criterion while crossing is empty"),
    "CROSSING_OCCUPIED": WarningRule("CROSSING_OCCUPIED", "High", 3, "PEDESTRIAN CROSSING - SLOW / STOP SAFELY",
                                     "PEDESTRIAN CROSSING SLOW/STOP", "Pedestrian in crossing; approaching vehicle",
                                     buzzer=True),
}

# Phrases that must never appear in a message (safety rule; enforced by tests).
FORBIDDEN_PHRASES = ("SAFE TO CROSS", "RUN", "GO BACK", "TURN BACK", "HURRY", "WALK NOW", "CROSS NOW")


def rule(code: str) -> WarningRule:
    try:
        return WARNING_RULES[code]
    except KeyError as exc:
        raise ValueError(f"Unknown warning code: {code}") from exc


def rank(code: str) -> int:
    return rule(code).rank


def is_active_warning(code: str) -> bool:
    return code not in ("IDLE", "CLEAR")
