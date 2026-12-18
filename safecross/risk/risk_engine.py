"""Risk assessment (FR-08, FR-09, Section 6.2 risk table).

Combines the pedestrian scene state with each approaching vehicle's
stopping-margin estimate into NORMAL / CAUTION / HIGH / UNCERTAIN, a scenario
label (S1-S4) and a human-readable explanation (transparency requirement).

Rules (all thresholds configurable in ``config/risk_parameters.yaml``):

* S2 - pedestrian ENTERING/CROSSING + approaching vehicle:
    HIGH if margin < high_margin_m, or measurements invalid (uncertain);
    otherwise CAUTION.  -> CROSSING_OCCUPIED
* S1 - pedestrian WAITING + approaching vehicle:
    CAUTION if speed > speed_caution_kmh or margin < caution_margin_m
    -> ADVANCE_CAUTION; invalid measurements -> UNCERTAIN (if configured).
* S3 - crossing empty + approaching vehicle above speed_caution_kmh
    -> CAUTION, SPEED_CAUTION.  (Speed-based warnings disabled when uncalibrated.)
* Pedestrian state UNKNOWN + approaching vehicle -> UNCERTAIN.
* Otherwise NORMAL (S4 / no conflict).
"""
from __future__ import annotations

from typing import Dict, List

from ..types import PedestrianSummary, RiskAssessment, VehicleEstimate
from ..vehicle.speed_estimator import mps
from .stopping_distance import StoppingModel


class RiskEngine:
    def __init__(self, params: Dict):
        self.model = StoppingModel.from_config(params.get("stopping_model", {}))
        th = params.get("thresholds", {})
        self.speed_caution_kmh = float(th.get("speed_caution_kmh", 30.0))
        self.caution_margin_m = float(th.get("caution_margin_m", 10.0))
        self.high_margin_m = float(th.get("high_margin_m", 0.0))
        pol = params.get("policy", {})
        self.presence_caution = bool(pol.get("presence_caution_when_uncertain", True))
        self.occupied_uncertain_high = bool(pol.get("occupied_uncertain_is_high", True))

    # ------------------------------------------------------------------
    def annotate_vehicle(self, v: VehicleEstimate) -> VehicleEstimate:
        """Fill stopping distance / margin for vehicles with valid measurements."""
        if v.measurement_valid and v.speed_kmh is not None and v.distance_m is not None:
            speed = mps(v.speed_kmh)
            v.stopping_distance_m = self.model.stopping_distance(speed)
            v.stopping_margin_m = self.model.margin(v.distance_m, speed)
        else:
            v.stopping_distance_m = None
            v.stopping_margin_m = None
        return v

    def assess(self, ped: PedestrianSummary, vehicles: List[VehicleEstimate]) -> RiskAssessment:
        for v in vehicles:
            self.annotate_vehicle(v)
        relevant = [v for v in vehicles if v.approaching and v.in_monitor_area]
        valid = [v for v in relevant if v.measurement_valid]
        invalid = [v for v in relevant if not v.measurement_valid]
        critical = min(valid, key=lambda v: v.stopping_margin_m) if valid else (invalid[0] if invalid else None)
        state = ped.state

        if state in ("ENTERING", "CROSSING"):
            return self._occupied(ped, valid, invalid, critical)
        if state == "WAITING":
            return self._waiting(ped, valid, invalid, critical)
        if state == "UNKNOWN":
            if relevant:
                return RiskAssessment("UNCERTAIN", "UNCERTAIN",
                                      f"Pedestrian state unknown ({ped.reason}) + approaching vehicle",
                                      "UNCERTAIN", critical, ["pedestrian state unknown", "vehicle approaching"])
            return RiskAssessment("NORMAL", "NONE", f"No approaching vehicle; {ped.reason}", "IDLE", None,
                                  ["pedestrian state unknown"])
        return self._empty(ped, valid, invalid, critical)

    # ------------------------------------------------------------------
    def _fmt(self, v: VehicleEstimate) -> str:
        return (f"vehicle #{v.track_id} {v.speed_kmh:.0f} km/h, {v.distance_m:.1f} m to crossing, "
                f"est. stopping distance {v.stopping_distance_m:.1f} m, margin {v.stopping_margin_m:+.1f} m")

    def _occupied(self, ped, valid, invalid, critical) -> RiskAssessment:
        if not valid and not invalid:
            return RiskAssessment("NORMAL", "S2", "Pedestrian in crossing; no approaching vehicle detected", "IDLE",
                                  None, ["crossing occupied"])
        unsafe = [v for v in valid if v.stopping_margin_m < self.high_margin_m]
        if unsafe:
            v = min(unsafe, key=lambda x: x.stopping_margin_m)
            return RiskAssessment("HIGH", "S2", f"Pedestrian in crossing + approaching vehicle + insufficient estimated "
                                  f"stopping margin ({self._fmt(v)})", "CROSSING_OCCUPIED", v,
                                  ["crossing occupied", "vehicle approaching", "stopping margin below threshold"])
        if invalid:
            v = invalid[0]
            level = "HIGH" if self.occupied_uncertain_high else "UNCERTAIN"
            return RiskAssessment(level, "S2", f"Pedestrian in crossing + approaching vehicle; stopping margin cannot be "
                                  f"estimated ({v.invalid_reason}) - treated as uncertain", "CROSSING_OCCUPIED", v,
                                  ["crossing occupied", "vehicle approaching", "measurement invalid"])
        return RiskAssessment("CAUTION", "S2", f"Pedestrian in crossing + approaching vehicle ({self._fmt(critical)})",
                              "CROSSING_OCCUPIED", critical, ["crossing occupied", "vehicle approaching"])

    def _waiting(self, ped, valid, invalid, critical) -> RiskAssessment:
        risky = [v for v in valid if v.speed_kmh > self.speed_caution_kmh or v.stopping_margin_m < self.caution_margin_m]
        if risky:
            v = min(risky, key=lambda x: x.stopping_margin_m)
            why = []
            if v.speed_kmh > self.speed_caution_kmh:
                why.append(f"speed above {self.speed_caution_kmh:.0f} km/h criterion")
            if v.stopping_margin_m < self.caution_margin_m:
                why.append(f"stopping margin below {self.caution_margin_m:.0f} m")
            return RiskAssessment("CAUTION", "S1", f"Pedestrian waiting + approaching vehicle with elevated risk "
                                  f"({', '.join(why)}; {self._fmt(v)})", "ADVANCE_CAUTION", v,
                                  ["pedestrian waiting", "vehicle approaching"] + why)
        if invalid and self.presence_caution:
            v = invalid[0]
            return RiskAssessment("UNCERTAIN", "S1", f"Pedestrian waiting + approaching vehicle; speed/distance "
                                  f"unavailable ({v.invalid_reason}) - presence-based caution", "UNCERTAIN", v,
                                  ["pedestrian waiting", "vehicle approaching", "measurement invalid"])
        if valid:
            return RiskAssessment("NORMAL", "S1", f"Pedestrian waiting; approaching vehicle within configured criteria "
                                  f"({self._fmt(critical)})", "IDLE", critical, ["pedestrian waiting"])
        return RiskAssessment("NORMAL", "S1", "Pedestrian waiting; no approaching vehicle", "IDLE", None,
                              ["pedestrian waiting"])

    def _empty(self, ped, valid, invalid, critical) -> RiskAssessment:
        speeding = [v for v in valid if v.speed_kmh > self.speed_caution_kmh]
        if speeding:
            v = max(speeding, key=lambda x: x.speed_kmh)
            return RiskAssessment("CAUTION", "S3", f"Crossing empty + vehicle approaching above the "
                                  f"{self.speed_caution_kmh:.0f} km/h criterion ({self._fmt(v)})", "SPEED_CAUTION", v,
                                  ["crossing empty", "vehicle approaching", "speed above criterion"])
        if invalid and not valid:
            return RiskAssessment("NORMAL", "S4", f"{ped.reason}; approaching vehicle speed unavailable "
                                  f"({invalid[0].invalid_reason}) - speed-based warnings disabled", "IDLE",
                                  invalid[0], ["crossing empty", "measurement invalid"])
        if valid:
            return RiskAssessment("NORMAL", "S4", f"{ped.reason}; approaching vehicle within configured criteria",
                                  "IDLE", critical, ["crossing empty"])
        return RiskAssessment("NORMAL", "S4", ped.reason or "No active crossing conflict identified", "IDLE", None,
                              ["crossing clear"])
