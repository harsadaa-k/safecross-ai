"""Pedestrian crossing-state estimation (FR-05, Section 3, T-04/T-05).

Each confirmed person track is located by its foot point (bottom-centre of the
box) relative to the configured waiting areas and crossing polygon. A zone
change is only accepted after ``confirm_frames`` consecutive frames (temporal
confirmation), which suppresses flicker from jittery boxes.

Per-track states: WAITING -> ENTERING -> CROSSING -> EXITING -> CLEAR.
The scene state aggregates all tracks with the most safety-relevant first:
CROSSING > ENTERING > UNKNOWN > WAITING > EXITING > CLEAR.

A track that disappears while inside the crossing (occlusion, missed
detections) produces UNKNOWN for ``occlusion_hold_s`` instead of an
unsupported "clear" claim. If the crossing polygon is not fully inside the
frame the scene state is UNKNOWN, never CLEAR.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from ..geometry.zones import CrossingZones
from ..types import PedestrianSummary, PedestrianTrackState, Track


@dataclass
class _PedTrack:
    track_id: int
    zone: str = "outside"            # committed zone
    candidate: Optional[str] = None
    candidate_count: int = 0
    entered_at: Optional[float] = None
    exited_at: Optional[float] = None
    state: str = "CLEAR"
    last_foot: tuple = (0.0, 0.0)
    last_seen: float = 0.0
    history: List[str] = field(default_factory=list)


class PedestrianStateEstimator:
    def __init__(self, zones: CrossingZones, confirm_frames: int = 3, entering_window_s: float = 1.0,
                 exiting_hold_s: float = 1.5, occlusion_hold_s: float = 2.0, min_confidence: float = 0.35,
                 exiting_max_s: float = 6.0):
        self.zones = zones
        self.confirm_frames = max(1, int(confirm_frames))
        self.entering_window_s = entering_window_s
        self.exiting_hold_s = exiting_hold_s
        self.exiting_max_s = max(exiting_max_s, exiting_hold_s)
        self.occlusion_hold_s = occlusion_hold_s
        self.min_confidence = min_confidence
        self._tracks: Dict[int, _PedTrack] = {}
        self._occluded_until: float = -1.0
        self.transitions: List[dict] = []  # scene-state transitions, for evaluation
        self._last_scene: Optional[str] = None

    @classmethod
    def from_config(cls, zones: CrossingZones, cfg: Dict) -> "PedestrianStateEstimator":
        return cls(zones, cfg.get("confirm_frames", 3), cfg.get("entering_window_s", 1.0), cfg.get("exiting_hold_s", 1.5),
                   cfg.get("occlusion_hold_s", 2.0), cfg.get("min_confidence", 0.35), cfg.get("exiting_max_s", 6.0))

    def reset(self) -> None:
        self._tracks.clear()
        self._occluded_until = -1.0
        self.transitions.clear()
        self._last_scene = None

    def update(self, tracks: List[Track], now_s: float, frame_size=None, detector_ok: bool = True) -> PedestrianSummary:
        people = [t for t in tracks if t.class_name == "person"]
        seen = set()
        for trk in people:
            pt = self._tracks.setdefault(trk.track_id, _PedTrack(trk.track_id))
            seen.add(trk.track_id)
            if trk.is_visible and trk.confidence >= self.min_confidence:
                pt.last_foot = trk.foot_px
                pt.last_seen = now_s
                self._observe(pt, self.zones.zone_of(trk.foot_px), now_s)
            self._advance(pt, now_s)

        # Tracks removed by the tracker: if last committed inside the crossing -> occlusion hold.
        for tid in [tid for tid in self._tracks if tid not in seen]:
            pt = self._tracks.pop(tid)
            if pt.zone == "crossing":
                self._occluded_until = max(self._occluded_until, now_s + self.occlusion_hold_s)

        per_track = [PedestrianTrackState(p.track_id, p.state, p.zone, p.last_foot) for p in self._tracks.values()]
        state, reason = self._aggregate(per_track, now_s, frame_size, detector_ok)
        if state != self._last_scene:
            self.transitions.append({"t": round(now_s, 3), "from": self._last_scene, "to": state})
            self._last_scene = state
        return PedestrianSummary(state, per_track, reason)

    # -- per-track logic -------------------------------------------------------
    def _observe(self, pt: _PedTrack, raw_zone: str, now_s: float) -> None:
        if raw_zone == pt.zone:
            pt.candidate, pt.candidate_count = None, 0
            return
        if raw_zone == pt.candidate:
            pt.candidate_count += 1
        else:
            pt.candidate, pt.candidate_count = raw_zone, 1
        if pt.candidate_count >= self.confirm_frames:
            prev = pt.zone
            pt.zone = raw_zone
            pt.candidate, pt.candidate_count = None, 0
            if raw_zone == "crossing":
                pt.entered_at = now_s
                pt.exited_at = None
            elif prev == "crossing":
                pt.exited_at = now_s

    def _advance(self, pt: _PedTrack, now_s: float) -> None:
        if pt.zone == "crossing":
            in_for = now_s - (pt.entered_at if pt.entered_at is not None else now_s)
            pt.state = "ENTERING" if in_for < self.entering_window_s else "CROSSING"
        elif pt.exited_at is not None and (now_s - pt.exited_at < self.exiting_hold_s or (
                pt.zone == "waiting" and now_s - pt.exited_at < self.exiting_max_s)):
            # Just left the crossing: walking away on the far kerb is EXITING, not WAITING.
            pt.state = "EXITING"
        elif pt.zone == "waiting":
            pt.state = "WAITING"
        else:
            pt.state = "CLEAR"
        if not pt.history or pt.history[-1] != pt.state:
            pt.history.append(pt.state)

    # -- scene aggregate --------------------------------------------------------
    def _aggregate(self, per_track: List[PedestrianTrackState], now_s: float, frame_size, detector_ok: bool):
        states = {p.state for p in per_track}
        n = lambda s: sum(1 for p in per_track if p.state == s)  # noqa: E731
        if "CROSSING" in states:
            return "CROSSING", f"{n('CROSSING') + n('ENTERING')} pedestrian(s) inside the crossing zone"
        if "ENTERING" in states:
            return "ENTERING", f"{n('ENTERING')} pedestrian(s) entering the crossing"
        if frame_size and not self.zones.crossing_fully_visible(*frame_size):
            return "UNKNOWN", "crossing zone not fully visible in frame - cannot confirm clear"
        if not detector_ok:
            return "UNKNOWN", "detector unavailable - pedestrian state unknown"
        if now_s < self._occluded_until:
            return "UNKNOWN", "pedestrian track lost inside crossing (possible occlusion)"
        if "WAITING" in states:
            return "WAITING", f"{n('WAITING')} pedestrian(s) in waiting area"
        if "EXITING" in states:
            return "EXITING", f"{n('EXITING')} pedestrian(s) leaving the crossing"
        return "CLEAR", "no pedestrian detected in the crossing zone"
