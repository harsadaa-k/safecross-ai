"""Vehicle direction, speed and distance-to-crossing estimates (FR-06, FR-07).

Measurements are only marked valid when the calibration is valid and the
track history is long and clean enough. Otherwise ``speed_kmh`` and
``distance_m`` stay ``None`` and ``invalid_reason`` says why; approach
direction can still be inferred in pixel space (not converted to units).
"""
from __future__ import annotations

from typing import Dict, Optional, Tuple

from ..geometry.distance import CrossingGeometry
from ..tracking.track_history import window
from ..types import Track, VehicleEstimate
from .speed_estimator import estimate_speed, kmh, linear_slope


class VehicleMotionEstimator:
    def __init__(self, geometry: CrossingGeometry, thresholds: Dict, measurement: Dict):
        self.geometry = geometry
        self.min_samples = int(measurement.get("min_track_samples", 6))
        self.min_span = float(measurement.get("min_track_span_s", 0.4))
        self.window_s = float(measurement.get("speed_window_s", 1.0))
        self.min_px_closing = float(measurement.get("min_pixel_closing_speed_pxps", 15.0))
        self.min_closing_kmh = float(thresholds.get("min_closing_speed_kmh", 3.0))
        self.max_plausible_kmh = float(thresholds.get("max_plausible_speed_kmh", 150.0))
        self.monitor_distance_m = float(thresholds.get("monitor_distance_m", 60.0))
        self.max_gap_s = float(measurement.get("max_history_gap_s", 0.2))
        self.max_height_ratio = float(measurement.get("max_box_height_ratio", 1.6))
        self.max_step_fraction = float(measurement.get("max_step_box_fraction", 0.5))
        self.min_step_px = float(measurement.get("min_step_px", 4.0))
        self.max_accel = float(measurement.get("max_speed_change_mps2", 8.0))
        self._last: Dict[int, Tuple[float, float]] = {}   # track_id -> (time, accepted speed m/s)

    def estimate(self, trk: Track, now_s: float, frame_size: Optional[Tuple[int, int]] = None) -> VehicleEstimate:
        geo = self.geometry
        foot = trk.foot_px
        hist = window(trk.history, now_s, self.window_s)
        times = [p.timestamp_s for p in hist]
        in_crossing = geo.in_crossing(foot)
        in_monitor = geo.zones.in_monitor_area(foot)

        # Pixel-space cues (always available, never shown as physical units).
        px_dist = geo.distance_to_crossing_px(foot)
        px_rate = None
        if len(hist) >= 3:
            px_rate = linear_slope(times, [geo.distance_to_crossing_px(p.foot_px) for p in hist])

        est = VehicleEstimate(track_id=trk.track_id, class_name=trk.class_name, foot_px=foot, approaching=False,
                              direction="unknown", measurement_valid=False, in_monitor_area=in_monitor,
                              in_crossing=in_crossing, pixel_distance=px_dist)

        reason = self._invalid_reason(trk, hist, frame_size)
        if reason is None:
            grounds = [geo.ground_point(p.foot_px) for p in hist]
            if any(g is None for g in grounds):
                reason = "ground projection failed"
            else:
                # Use only the continuous part of the history: after a detection gap or a jump
                # no vehicle could make, the earlier points may belong to another object.
                start = self._segment_start(times, hist)
                hist, times, grounds = hist[start:], times[start:], grounds[start:]
                if len(hist) < self.min_samples:
                    reason = "track re-acquired; measuring again"
            if reason is None:
                sp = estimate_speed(times, grounds, self.min_samples, self.min_span)
                dists = [geo.distance_to_crossing_m(p.foot_px) for p in hist]
                d_rate = linear_slope(times, dists)
                dist_now = geo.distance_to_crossing_m(foot)
                if sp is None or d_rate is None or dist_now is None:
                    reason = "track history too short for a speed estimate"
                elif sp.speed_kmh > self.max_plausible_kmh:
                    reason = f"implausible speed estimate ({sp.speed_kmh:.0f} km/h) rejected"
                elif not self._physically_consistent(trk.track_id, now_s, sp.speed_mps):
                    reason = "speed changing implausibly fast (possible track mix-up); not shown"
                else:
                    est.measurement_valid = True
                    est.speed_kmh = sp.speed_kmh
                    est.distance_m = dist_now
                    est.closing_speed_kmh = kmh(-d_rate)
                    if dist_now > self.monitor_distance_m:
                        est.in_monitor_area = False
        est.invalid_reason = reason or ""

        # Direction: calibrated closing speed when valid, else pixel closing rate.
        if est.measurement_valid:
            c = est.closing_speed_kmh
            est.direction = "approaching" if c > self.min_closing_kmh else "receding" if c < -self.min_closing_kmh else "stationary"
            if est.direction == "approaching" and c > 0.1:
                est.time_to_crossing_s = est.distance_m / (c / 3.6)
        elif px_rate is not None:
            est.direction = ("approaching" if -px_rate > self.min_px_closing else
                             "receding" if px_rate > self.min_px_closing else "stationary")
        # Inside the crossing the distance is 0 so the closing rate vanishes; a vehicle
        # still moving there is treated as an active conflict, not as "stationary".
        if in_crossing and est.measurement_valid and est.speed_kmh > self.min_closing_kmh and est.direction != "receding":
            est.direction = "approaching"
        est.approaching = est.direction == "approaching"
        return est

    def _physically_consistent(self, track_id: int, now_s: float, speed_mps: float) -> bool:
        """Reject an estimate that differs from this track's last accepted one by more than
        ``max_speed_change_mps2`` x elapsed time (+0.5 m/s). Vehicles cannot change speed that
        fast; such jumps come from a track mixing two objects. Comparison is only against an
        estimate from the last 0.5 s, so a rejected track is re-measured afresh after that."""
        for tid in [k for k, (ts, _) in self._last.items() if now_s - ts > 2.0]:
            del self._last[tid]
        prev = self._last.get(track_id)
        if prev is not None and 0 < now_s - prev[0] <= 0.5:
            if abs(speed_mps - prev[1]) > self.max_accel * (now_s - prev[0]) + 0.5:
                return False
        self._last[track_id] = (now_s, speed_mps)
        return True

    def _segment_start(self, times, hist) -> int:
        """Index of the first point after the last break in the history. A break is:

        * a detection gap longer than ``max_history_gap_s``;
        * a foot point that lands more than ``max_step_box_fraction`` x the box size away from
          where the track's own recent motion predicts (the track jumped to another object);
        * a sudden box-height change of more than ``max_box_height_ratio`` (a different or
          merged object).

        Steps are judged in pixels against the box size, not in metres: far from the camera one
        pixel of jitter is several metres on the ground, so a metric test would fire on noise.
        """
        start = 0
        for i in range(1, len(times)):
            a, b = hist[i - 1], hist[i]
            dt = times[i] - times[i - 1]
            # Predicted position from the previous ~3 points of the current segment.
            j = max(start, i - 4)
            px, py = a.foot_px
            if i - 1 > j and times[i - 1] > times[j]:
                span = times[i - 1] - times[j]
                px += (a.foot_px[0] - hist[j].foot_px[0]) / span * dt
                py += (a.foot_px[1] - hist[j].foot_px[1]) / span * dt
            miss = ((b.foot_px[0] - px) ** 2 + (b.foot_px[1] - py) ** 2) ** 0.5
            h0 = max(1e-6, a.bbox_xyxy[3] - a.bbox_xyxy[1])
            h1 = max(1e-6, b.bbox_xyxy[3] - b.bbox_xyxy[1])
            size = max(h0, h1, a.bbox_xyxy[2] - a.bbox_xyxy[0], b.bbox_xyxy[2] - b.bbox_xyxy[0])
            if (dt > self.max_gap_s or miss > max(self.min_step_px, self.max_step_fraction * size)
                    or max(h0, h1) / min(h0, h1) > self.max_height_ratio):
                start = i
        return start

    def _invalid_reason(self, trk: Track, hist, frame_size) -> Optional[str]:
        if not self.geometry.calibration.valid:
            return "uncalibrated" if not self.geometry.calibration.invalidated_reason else self.geometry.calibration.describe()
        if trk.lost_frames > 3:
            return "track temporarily lost"
        if len(hist) < self.min_samples:
            return "track history too short"
        if frame_size:
            w, h = frame_size
            x1, y1, x2, y2 = trk.bbox_xyxy
            if y2 >= h - 2 or x1 <= 1 or x2 >= w - 2:
                return "vehicle partly outside frame (ground contact not visible)"
        return None
