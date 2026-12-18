"""Coordinates one frame through all SafeCross modules (Section 5, 6.1).

frame -> detector -> tracker -> pedestrian state + vehicle motion -> risk
      -> warning state manager -> event log + optional ESP32 -> FrameResult
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np

from .config import AppConfig, load_config
from .detection.detector import BaseDetector, create_detector
from .geometry.calibration import Calibration
from .geometry.camera_motion import CameraMotionMonitor
from .geometry.distance import CrossingGeometry
from .geometry.zones import CrossingZones
from .hardware.serial_client import SerialClient
from .logging.event_logger import EventLogger
from .pedestrian.state_estimator import PedestrianStateEstimator
from .risk.risk_engine import RiskEngine
from .tracking.tracker import Tracker
from .vehicle.speed_estimator import estimate_speed
from .types import Detection, FrameResult, Track, WarningEvent
from .vehicle.motion_estimator import VehicleMotionEstimator
from .video.frame_manager import FrameManager
from .video.source import VideoSource
from .visualization.annotator import annotate
from .warnings.message_builder import MessageBuilder
from .warnings.state_manager import WarningStateManager

log = logging.getLogger(__name__)


@dataclass
class RunStats:
    frames: int = 0
    processing_ms_total: float = 0.0
    wall_start: float = field(default_factory=time.monotonic)
    events: List[WarningEvent] = field(default_factory=list)

    def summary(self) -> Dict:
        lat = [e.latency_ms for e in self.events if e.latency_ms is not None and e.warning_code not in ("IDLE",)]
        lat_v = [e.latency_video_s for e in self.events if e.latency_video_s is not None]
        elapsed = max(1e-9, time.monotonic() - self.wall_start)
        return {
            "frames": self.frames,
            "avg_processing_ms": round(self.processing_ms_total / self.frames, 2) if self.frames else None,
            "pipeline_fps": round(1000.0 * self.frames / self.processing_ms_total, 2) if self.processing_ms_total else None,
            "wall_fps": round(self.frames / elapsed, 2),
            "events": len(self.events),
            "warning_codes": [e.warning_code for e in self.events],
            "mean_latency_ms": round(sum(lat) / len(lat), 1) if lat else None,
            "mean_latency_video_s": round(sum(lat_v) / len(lat_v), 3) if lat_v else None,
        }


class SafeCrossPipeline:
    def __init__(self, config: AppConfig, frame_size: Tuple[int, int], detector: Optional[BaseDetector] = None,
                 source_name: str = "", logger: Optional[EventLogger] = None, serial: Optional[SerialClient] = None,
                 enable_logging: bool = True, annotate_frames: bool = True):
        self.config = config
        self.frame_size = tuple(frame_size)
        s, r = config.settings, config.risk
        self.source_name = source_name
        self.zones = CrossingZones.from_dict(config.zones, self.frame_size)
        self.calibration = Calibration.from_dict(config.calibration, self.frame_size)
        self.geometry = CrossingGeometry(self.zones, self.calibration)
        cm = s.get("camera_motion", {})
        self.camera_monitor = CameraMotionMonitor(cm.get("enabled", True), cm.get("check_every_n_frames", 15),
                                                  cm.get("max_shift_px", 8.0), cm.get("consecutive_checks", 3))
        self.detector = detector
        self.tracker = Tracker.from_config(s.get("tracker", {}))
        self.pedestrians = PedestrianStateEstimator.from_config(self.zones, r.get("pedestrian_state", {}))
        self.motion = VehicleMotionEstimator(self.geometry, r.get("thresholds", {}), r.get("measurement", {}))
        self.risk_engine = RiskEngine(r)
        hw = s.get("hardware", {})
        self.messages = MessageBuilder(r.get("messages"), int(hw.get("max_message_chars", 48)))
        self.warnings = WarningStateManager(r.get("warning_state", {}), self.messages)
        lg = s.get("logging", {})
        self.logger = logger or EventLogger(lg.get("output_dir", "outputs"), lg.get("events_file_prefix", "events"),
                                            lg.get("write_csv", True), enabled=enable_logging)
        self.serial = serial if serial is not None else SerialClient.from_config(hw)
        self.annotate_frames = annotate_frames
        self.stats = RunStats()
        self._fps_ema = 0.0
        self.detector_error = ""
        ps = r.get("pedestrian_state", {})
        self.max_pedestrian_speed_mps = float(ps.get("max_pedestrian_speed_mps", 4.0))
        self._meas = r.get("measurement", {})
        self._rider_ids: set = set()

    @property
    def simulation(self) -> bool:
        return bool(getattr(self.detector, "simulation", False))

    def recalibrate(self, calibration: Optional[Dict] = None) -> None:
        """Re-apply calibration (after the operator re-measured) and reset the camera-motion reference."""
        if calibration is not None:
            self.config.calibration = calibration
        self.calibration = Calibration.from_dict(self.config.calibration, self.frame_size)
        self.geometry.calibration = self.calibration
        self.geometry.refresh()
        self.camera_monitor.reset()

    def _split_riders(self, tracks: List[Track]) -> Tuple[List[Track], List[Track]]:
        """Return (tracks for the pedestrian estimator, person tracks re-labelled as riders).

        Needs valid calibration (a speed in m/s). A person is first flagged as a rider only while
        on the road outside the crossing and waiting areas, moving faster than
        ``max_pedestrian_speed_mps``. On the zebra or a kerb a flagged rider stays a rider only
        while still moving that fast; anyone slow there is a pedestrian, so someone walking or
        standing on the zebra is never hidden.
        """
        if not self.calibration.valid or self.max_pedestrian_speed_mps <= 0:
            return list(tracks), []
        keep, riders = [], []
        win = float(self._meas.get("speed_window_s", 1.0))
        for t in tracks:
            if t.class_name != "person":
                keep.append(t)
                continue
            hist = [h for h in t.history if h.timestamp_s >= t.timestamp_s - win]
            ground = [self.calibration.image_to_ground(h.foot_px) for h in hist]
            est = estimate_speed([h.timestamp_s for h in hist], ground,
                                 int(self._meas.get("min_track_samples", 6)),
                                 float(self._meas.get("min_track_span_s", 0.4))) if hist else None
            fast = est is not None and est.speed_mps > self.max_pedestrian_speed_mps
            if self.zones.zone_of(t.foot_px) != "outside":
                # On the zebra / kerb: stays a rider only if it was already one *and* is still
                # moving at vehicle speed. Anything slow there is a pedestrian.
                if not fast:
                    self._rider_ids.discard(t.track_id)
            elif fast:
                self._rider_ids.add(t.track_id)
            if t.track_id in self._rider_ids:
                riders.append(replace(t, class_name="motorcycle"))
            else:
                keep.append(t)
        return keep, riders

    def process(self, frame: np.ndarray, frame_index: int, video_t: float, wall_t: Optional[float] = None,
                detections: Optional[List[Detection]] = None) -> FrameResult:
        t0 = time.perf_counter()
        wall_t = time.monotonic() if wall_t is None else wall_t

        # 1. Camera motion check -> calibration validity (Section 14).
        if frame is not None and self.calibration.valid:
            status = self.camera_monitor.update(frame)
            if status.moved:
                self.calibration.invalidate(f"camera moved ~{status.shift_px:.0f}px since calibration")
                self.geometry.refresh()

        # 2. Detection (robust to model failures).
        detector_ok = True
        if detections is None:
            try:
                detections = self.detector.detect(frame, frame_index) if self.detector is not None else []
                self.detector_error = ""
            except Exception as exc:  # keep running, report uncertainty
                log.exception("Detector failed")
                self.detector_error = str(exc)
                detections, detector_ok = [], False

        # 3. Tracking.
        tracks = self.tracker.update(detections, video_t)

        # 4. Pedestrian state. Persons moving at vehicle speed on the road are riders whose
        #    motorcycle was not detected: they are handled as two-wheelers, not pedestrians.
        people, riders = self._split_riders(tracks)
        ped = self.pedestrians.update(people, video_t, self.frame_size, detector_ok)

        # 5. Vehicle motion.
        vehicles = [self.motion.estimate(t, video_t, self.frame_size)
                    for t in [t for t in tracks if t.class_name == "motorcycle"] + riders]

        # 6-7. Risk.
        risk = self.risk_engine.assess(ped, vehicles)

        # 8. Warning decision with persistence.
        decision = self.warnings.update(risk, video_t, wall_t, ped.state)
        if decision.event is not None:
            self.stats.events.append(decision.event)
            self.logger.log(decision.event, self.source_name, self.simulation)

        # 10. Hardware (only on change or heartbeat; never raises).
        self.serial.send_state(decision.code, self.messages.short(decision.code))

        proc_ms = (time.perf_counter() - t0) * 1000.0
        inst = 1000.0 / proc_ms if proc_ms > 0 else 0.0
        self._fps_ema = inst if self._fps_ema == 0 else 0.9 * self._fps_ema + 0.1 * inst
        self.stats.frames += 1
        self.stats.processing_ms_total += proc_ms

        result = FrameResult(
            frame_index=frame_index,
            timestamp=datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            video_time_s=video_t,
            detections=detections,
            tracks=tracks,
            pedestrian=ped,
            vehicles=vehicles,
            risk=risk,
            warning=decision,
            calibration_valid=self.calibration.valid,
            calibration_note=self.calibration.describe(),
            processing_ms=proc_ms,
            fps=self._fps_ema,
            simulation=self.simulation,
            hardware_status=self.serial.status,
        )
        if self.annotate_frames and frame is not None:
            result.annotated_frame = annotate(frame, result, self.zones)
        return result


def run_video(source, config: Optional[AppConfig] = None, max_frames: Optional[int] = None,
              on_result: Optional[Callable[[FrameResult], bool]] = None, realtime: bool = False,
              enable_logging: bool = True, annotate_frames: bool = True, detector: Optional[BaseDetector] = None,
              serial: Optional[SerialClient] = None) -> Tuple[SafeCrossPipeline, Dict]:
    """Process a whole video (or camera stream). ``on_result`` may return False to stop early."""
    config = config or load_config()
    vs = VideoSource(source, config.settings.get("video", {}).get("max_read_failures", 30)).open()
    try:
        fm = FrameManager(vs, config.settings.get("video", {}).get("process_width"), realtime)
        size = fm.output_size
        det = detector or create_detector(config.settings.get("detector", {}), vs.source, size, config.zones)
        pipe = SafeCrossPipeline(config, size, det, source_name=vs.name, enable_logging=enable_logging,
                                 annotate_frames=annotate_frames, serial=serial)
        for pkt in fm.frames():
            res = pipe.process(pkt.frame, pkt.frame_index, pkt.timestamp_s)
            if on_result is not None and on_result(res) is False:
                break
            if max_frames is not None and pkt.frame_index + 1 >= max_frames:
                break
        summary = pipe.stats.summary()
        summary.update({"source": vs.name, "detector": det.describe(), "camera_disconnected": vs.disconnected,
                        "calibration": pipe.calibration.describe(), "simulation": pipe.simulation,
                        "frame_size": list(size), "video_fps": vs.fps,
                        "log_file": str(pipe.logger.jsonl_path) if enable_logging else None})
        pipe.serial.close()
        return pipe, summary
    finally:
        vs.release()
