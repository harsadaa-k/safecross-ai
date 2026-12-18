"""Warning state transitions with persistence/hysteresis (FR-10, Section 3, 7).

* Escalation to a higher-priority warning needs ``raise_confirm_frames``
  consecutive frames of the higher candidate.
* Switching between warnings of equal priority needs ``change_confirm_frames``.
* De-escalation needs the lower-risk condition to persist for
  ``clear_confirm_s`` and the active warning to have been shown for at least
  ``min_hold_s`` - so one missed detection never makes the warning flicker.
* When an active warning ends, CLEAR is shown for ``clear_display_s`` and the
  system returns to IDLE.

Each change produces a ``WarningEvent`` with the measured latency from the first
frame meeting the trigger condition to the issued warning (Section 13.1).
"""
from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone
from typing import Dict, Optional

from ..types import RiskAssessment, WarningDecision, WarningEvent
from .message_builder import MessageBuilder
from .rules import is_active_warning, rank, rule


class WarningStateManager:
    def __init__(self, cfg: Dict, messages: Optional[MessageBuilder] = None):
        self.raise_frames = int(cfg.get("raise_confirm_frames", 3))
        self.change_frames = int(cfg.get("change_confirm_frames", 4))
        self.clear_confirm_s = float(cfg.get("clear_confirm_s", 1.5))
        self.min_hold_s = float(cfg.get("min_hold_s", 1.0))
        self.clear_display_s = float(cfg.get("clear_display_s", 2.0))
        self.messages = messages or MessageBuilder()
        self.reset()

    def reset(self) -> None:
        self.code = "IDLE"
        self.since = 0.0
        self._pending: Optional[str] = None
        self._pending_count = 0
        self._pending_first_t: Optional[float] = None
        self._pending_first_wall: Optional[float] = None
        self._lower_since: Optional[float] = None
        self._lower_since_wall: Optional[float] = None
        self._last_risk: Optional[RiskAssessment] = None

    def update(self, risk: RiskAssessment, video_t: float, wall_t: Optional[float] = None,
               pedestrian_state: str = "") -> WarningDecision:
        wall_t = time.monotonic() if wall_t is None else wall_t
        cand = risk.candidate_warning
        cur = self.code
        target: Optional[str] = None
        first_t, first_wall = video_t, wall_t

        if cand == cur or (cand == "IDLE" and cur in ("IDLE", "CLEAR")):
            self._clear_pending()
            self._lower_since = self._lower_since_wall = None
            if cur == "CLEAR" and video_t - self.since >= self.clear_display_s:
                target = "IDLE"
        elif rank(cand) > rank(cur) or (not is_active_warning(cur) and is_active_warning(cand)):
            self._lower_since = self._lower_since_wall = None
            self._track_pending(cand, video_t, wall_t)
            if self._pending_count >= self.raise_frames:
                target = cand
                first_t, first_wall = self._pending_first_t, self._pending_first_wall
        elif rank(cand) == rank(cur):
            self._lower_since = self._lower_since_wall = None
            self._track_pending(cand, video_t, wall_t)
            if self._pending_count >= self.change_frames:
                target = cand
                first_t, first_wall = self._pending_first_t, self._pending_first_wall
        else:  # lower-risk candidate while a warning is active -> confirm before clearing
            self._clear_pending()
            if self._lower_since is None:
                self._lower_since, self._lower_since_wall = video_t, wall_t
            held = video_t - self.since >= self.min_hold_s
            if held and video_t - self._lower_since >= self.clear_confirm_s:
                target = cand if is_active_warning(cand) else "CLEAR"
                first_t, first_wall = self._lower_since, self._lower_since_wall

        event = None
        changed = False
        if target is not None and target != cur:
            event = self._make_event(target, cur, risk, video_t, first_t, wall_t, first_wall, pedestrian_state)
            self.code = target
            self.since = video_t
            self._clear_pending()
            self._lower_since = self._lower_since_wall = None
            changed = True
        self._last_risk = risk
        r = rule(self.code)
        return WarningDecision(self.code, self.messages.message(self.code), r.priority, self.since, changed, event,
                               pending_code=self._pending)

    # ------------------------------------------------------------------
    def _track_pending(self, cand: str, video_t: float, wall_t: float) -> None:
        if cand != self._pending:
            self._pending = cand
            self._pending_count = 0
            self._pending_first_t, self._pending_first_wall = video_t, wall_t
        self._pending_count += 1

    def _clear_pending(self) -> None:
        self._pending = None
        self._pending_count = 0
        self._pending_first_t = self._pending_first_wall = None

    def _make_event(self, code, prev, risk: RiskAssessment, video_t, first_t, wall_t, first_wall, ped_state):
        r = rule(code)
        reason = risk.reason if is_active_warning(code) else (
            f"Previous warning {prev} ended; condition cleared for >= {self.clear_confirm_s:.1f}s" if code == "CLEAR"
            else "Returned to monitoring")
        veh = risk.critical_vehicle.to_dict() if (risk.critical_vehicle is not None and is_active_warning(code)) else None
        return WarningEvent(
            event_id=uuid.uuid4().hex[:12],
            timestamp=datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            video_time_s=round(video_t, 3),
            warning_code=code,
            priority=r.priority,
            message=self.messages.message(code),
            reason=reason,
            risk_level=risk.level,
            scenario=risk.scenario,
            pedestrian_state=ped_state,
            previous_code=prev,
            vehicle=veh,
            latency_ms=round((wall_t - first_wall) * 1000.0, 1) if first_wall is not None else None,
            latency_video_s=round(video_t - first_t, 3) if first_t is not None else None,
        )
