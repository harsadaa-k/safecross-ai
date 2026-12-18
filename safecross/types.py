"""Data contracts exchanged between SafeCross modules (Section 10).

All modules exchange these dataclasses rather than ad-hoc dictionaries, so the
interfaces are documented in one place. ``to_dict`` helpers produce the
JSON-friendly shapes described in the requirements document.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Tuple

BBox = Tuple[float, float, float, float]  # x1, y1, x2, y2 in pixels
Point = Tuple[float, float]

# --- Enumerations kept as plain strings for readable logs/JSON -------------
PEDESTRIAN_STATES = ("WAITING", "ENTERING", "CROSSING", "EXITING", "CLEAR", "UNKNOWN")
RISK_LEVELS = ("NORMAL", "CAUTION", "HIGH", "UNCERTAIN")
WARNING_CODES = (
    "IDLE",
    "ADVANCE_CAUTION",
    "CROSSING_OCCUPIED",
    "SPEED_CAUTION",
    "UNCERTAIN",
    "CLEAR",
)


@dataclass
class Detection:
    class_name: str            # "person" | "motorcycle"
    confidence: float          # 0.0 - 1.0
    bbox_xyxy: BBox

    def to_dict(self) -> Dict[str, Any]:
        return {
            "class_name": self.class_name,
            "confidence": round(float(self.confidence), 3),
            "bbox_xyxy": [round(float(v), 1) for v in self.bbox_xyxy],
        }


@dataclass
class TrackPoint:
    timestamp_s: float
    centroid_px: Point
    foot_px: Point             # bottom-centre of the box = approximate ground contact
    bbox_xyxy: BBox


@dataclass
class Track:
    track_id: int
    class_name: str
    bbox_xyxy: BBox
    centroid_px: Point
    foot_px: Point
    timestamp_s: float
    confidence: float
    hits: int = 0
    lost_frames: int = 0       # frames since the last matched detection
    confirmed: bool = False
    history: List[TrackPoint] = field(default_factory=list)

    @property
    def is_visible(self) -> bool:
        return self.lost_frames == 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "track_id": self.track_id,
            "class_name": self.class_name,
            "bbox_xyxy": [round(float(v), 1) for v in self.bbox_xyxy],
            "centroid_px": [round(float(v), 1) for v in self.centroid_px],
            "timestamp_s": round(float(self.timestamp_s), 3),
        }


@dataclass
class PedestrianTrackState:
    track_id: int
    state: str                 # one of PEDESTRIAN_STATES (CLEAR == outside zones)
    zone: str                  # raw zone this frame: crossing / waiting / outside / lost
    foot_px: Point


@dataclass
class PedestrianSummary:
    state: str                 # aggregate scene state
    tracks: List[PedestrianTrackState] = field(default_factory=list)
    reason: str = ""

    @property
    def occupied(self) -> bool:
        return self.state in ("ENTERING", "CROSSING")


@dataclass
class VehicleEstimate:
    track_id: int
    class_name: str
    foot_px: Point
    approaching: bool
    direction: str                         # "approaching" | "receding" | "stationary" | "unknown"
    measurement_valid: bool
    invalid_reason: str = ""
    speed_kmh: Optional[float] = None      # None = unavailable / uncalibrated
    distance_m: Optional[float] = None
    closing_speed_kmh: Optional[float] = None
    in_monitor_area: bool = False
    in_crossing: bool = False
    stopping_distance_m: Optional[float] = None
    stopping_margin_m: Optional[float] = None
    time_to_crossing_s: Optional[float] = None
    pixel_distance: Optional[float] = None  # uncalibrated fallback cue

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        for k, v in list(d.items()):
            if isinstance(v, float):
                d[k] = round(v, 2)
        d["foot_px"] = [round(float(v), 1) for v in self.foot_px]
        return d


@dataclass
class RiskAssessment:
    level: str                              # one of RISK_LEVELS
    scenario: str                           # S1 / S2 / S3 / S4 / UNCERTAIN / NONE
    reason: str
    candidate_warning: str                  # warning code suggested by the rules
    critical_vehicle: Optional[VehicleEstimate] = None
    factors: List[str] = field(default_factory=list)


@dataclass
class WarningEvent:
    event_id: str
    timestamp: str                          # ISO-8601 wall clock
    video_time_s: float
    warning_code: str
    priority: str
    message: str
    reason: str
    risk_level: str = "NORMAL"
    scenario: str = ""
    pedestrian_state: str = ""
    previous_code: str = ""
    vehicle: Optional[Dict[str, Any]] = None
    latency_ms: Optional[float] = None      # trigger-condition first seen -> warning issued
    latency_video_s: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class WarningDecision:
    code: str
    message: str
    priority: str
    since_video_s: float
    changed: bool
    event: Optional[WarningEvent] = None
    pending_code: Optional[str] = None      # candidate awaiting confirmation


@dataclass
class FrameResult:
    frame_index: int
    timestamp: str
    video_time_s: float
    detections: List[Detection]
    tracks: List[Track]
    pedestrian: PedestrianSummary
    vehicles: List[VehicleEstimate]
    risk: RiskAssessment
    warning: WarningDecision
    calibration_valid: bool
    calibration_note: str
    processing_ms: float
    fps: float
    annotated_frame: Any = None             # numpy BGR image (not serialised)
    simulation: bool = False
    hardware_status: str = "disabled"

    @property
    def pedestrian_state(self) -> str:
        return self.pedestrian.state

    def to_dict(self) -> Dict[str, Any]:
        """FrameResult shape from Section 10.2 (without the image)."""
        return {
            "frame_index": self.frame_index,
            "timestamp": self.timestamp,
            "video_time_s": round(self.video_time_s, 3),
            "pedestrian_state": self.pedestrian.state,
            "vehicles": [v.to_dict() for v in self.vehicles],
            "risk_level": self.risk.level,
            "risk_reason": self.risk.reason,
            "scenario": self.risk.scenario,
            "warning_code": self.warning.code,
            "warning_message": self.warning.message,
            "warning_priority": self.warning.priority,
            "calibration_valid": self.calibration_valid,
            "processing_ms": round(self.processing_ms, 2),
            "fps": round(self.fps, 2),
            "simulation": self.simulation,
            "hardware_status": self.hardware_status,
        }
