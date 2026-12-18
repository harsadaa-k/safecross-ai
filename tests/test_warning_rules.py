"""Risk rules S1/S2/S3/S4 + uncertain conditions, warning persistence and message safety."""
import re

import pytest

from safecross.risk.risk_engine import RiskEngine
from safecross.types import PedestrianSummary, RiskAssessment, VehicleEstimate
from safecross.warnings.message_builder import MessageBuilder, validate_message
from safecross.warnings.rules import FORBIDDEN_PHRASES, WARNING_RULES
from safecross.warnings.state_manager import WarningStateManager

PARAMS = {
    "stopping_model": {"reaction_time_s": 1.5, "deceleration_mps2": 4.5, "road_condition_factor": 1.0,
                       "safety_buffer_m": 3.0, "uncertainty_fraction": 0.1},
    "thresholds": {"speed_caution_kmh": 30.0, "caution_margin_m": 10.0, "high_margin_m": 0.0},
    "policy": {"presence_caution_when_uncertain": True, "occupied_uncertain_is_high": True},
}


def veh(speed=None, dist=None, approaching=True, valid=True, reason=""):
    return VehicleEstimate(track_id=7, class_name="motorcycle", foot_px=(600, 300), approaching=approaching,
                           direction="approaching" if approaching else "receding", measurement_valid=valid,
                           invalid_reason=reason, speed_kmh=speed if valid else None,
                           distance_m=dist if valid else None, in_monitor_area=True)


def ped(state):
    return PedestrianSummary(state, [], f"ped {state}")


@pytest.fixture
def engine():
    return RiskEngine(PARAMS)


# --- S2 -------------------------------------------------------------------
def test_s2_crossing_unsafe_margin_is_high(engine):
    r = engine.assess(ped("CROSSING"), [veh(45, 30)])
    assert (r.level, r.candidate_warning, r.scenario) == ("HIGH", "CROSSING_OCCUPIED", "S2")
    assert "stopping margin" in r.reason


def test_s2_crossing_safe_margin_is_caution(engine):
    r = engine.assess(ped("ENTERING"), [veh(20, 55)])
    assert (r.level, r.candidate_warning) == ("CAUTION", "CROSSING_OCCUPIED")


def test_s2_crossing_invalid_measurement_is_high_uncertain(engine):
    r = engine.assess(ped("CROSSING"), [veh(valid=False, reason="uncalibrated")])
    assert r.level == "HIGH" and r.candidate_warning == "CROSSING_OCCUPIED"
    assert "cannot be estimated" in r.reason


def test_s2_no_vehicle_no_warning(engine):
    r = engine.assess(ped("CROSSING"), [])
    assert r.candidate_warning == "IDLE"


# --- S1 -------------------------------------------------------------------
def test_s1_waiting_fast_vehicle_advance_caution(engine):
    r = engine.assess(ped("WAITING"), [veh(45, 55)])
    assert (r.level, r.candidate_warning, r.scenario) == ("CAUTION", "ADVANCE_CAUTION", "S1")


def test_s1_waiting_slow_far_vehicle_normal(engine):
    r = engine.assess(ped("WAITING"), [veh(15, 50)])
    assert (r.level, r.candidate_warning) == ("NORMAL", "IDLE")


def test_s1_waiting_uncalibrated_is_uncertain(engine):
    r = engine.assess(ped("WAITING"), [veh(valid=False, reason="uncalibrated")])
    assert (r.level, r.candidate_warning) == ("UNCERTAIN", "UNCERTAIN")


# --- S3 -------------------------------------------------------------------
def test_s3_empty_speeding_speed_caution(engine):
    r = engine.assess(ped("CLEAR"), [veh(60, 50)])
    assert (r.level, r.candidate_warning, r.scenario) == ("CAUTION", "SPEED_CAUTION", "S3")


def test_s3_empty_normal_speed_no_warning(engine):
    r = engine.assess(ped("CLEAR"), [veh(22, 20)])
    assert r.candidate_warning == "IDLE"


def test_s3_uncalibrated_never_speed_warning(engine):
    r = engine.assess(ped("CLEAR"), [veh(valid=False, reason="uncalibrated")])
    assert r.candidate_warning == "IDLE" and "disabled" in r.reason


# --- S4 / other -------------------------------------------------------------
def test_receding_vehicle_ignored(engine):
    r = engine.assess(ped("CROSSING"), [veh(60, 10, approaching=False)])
    assert r.candidate_warning == "IDLE"


def test_vehicle_outside_monitor_area_ignored(engine):
    v = veh(60, 80)
    v.in_monitor_area = False
    assert engine.assess(ped("CLEAR"), [v]).candidate_warning == "IDLE"


def test_unknown_pedestrian_state_with_vehicle_is_uncertain(engine):
    r = engine.assess(ped("UNKNOWN"), [veh(40, 30)])
    assert (r.level, r.candidate_warning) == ("UNCERTAIN", "UNCERTAIN")


def test_stopping_values_attached_to_vehicle(engine):
    v = veh(36, 40)  # 10 m/s -> 15 + 11.1 = 26.1 m
    engine.assess(ped("CLEAR"), [v])
    assert v.stopping_distance_m == pytest.approx(26.11, abs=0.01)
    assert v.stopping_margin_m == pytest.approx(40 - 26.11 - 3 - 4, abs=0.01)


# --- persistence / hysteresis ---------------------------------------------------
def risk(code, level="CAUTION"):
    return RiskAssessment(level, "S", "reason", code)


def drive(mgr, seq, fps=20.0, t0=0.0):
    out = []
    for i, code in enumerate(seq):
        out.append(mgr.update(risk(code), t0 + i / fps, t0 + i / fps))
    return out


CFG = {"raise_confirm_frames": 3, "change_confirm_frames": 4, "clear_confirm_s": 1.5, "min_hold_s": 1.0,
       "clear_display_s": 2.0}


def test_escalation_needs_confirmation_frames():
    m = WarningStateManager(CFG)
    d = drive(m, ["CROSSING_OCCUPIED", "CROSSING_OCCUPIED"])
    assert d[-1].code == "IDLE"
    d = drive(m, ["CROSSING_OCCUPIED"], t0=0.1)
    assert d[-1].code == "CROSSING_OCCUPIED" and d[-1].changed
    assert d[-1].event.latency_video_s == pytest.approx(0.1)


def test_single_missed_frame_does_not_clear():
    m = WarningStateManager(CFG)
    seq = ["CROSSING_OCCUPIED"] * 30 + ["IDLE"] + ["CROSSING_OCCUPIED"] * 5 + ["IDLE"] * 3 + ["CROSSING_OCCUPIED"] * 5
    codes = [d.code for d in drive(m, seq)]
    first = codes.index("CROSSING_OCCUPIED")
    assert all(c == "CROSSING_OCCUPIED" for c in codes[first:])


def test_clear_after_confirmation_then_idle():
    m = WarningStateManager(CFG)
    seq = ["SPEED_CAUTION"] * 40 + ["IDLE"] * 100
    ds = drive(m, seq)
    codes = [d.code for d in ds]
    assert "CLEAR" in codes and codes[-1] == "IDLE"
    t_clear = ds[codes.index("CLEAR")]
    # clearing only after clear_confirm_s of the lower condition
    assert codes.index("CLEAR") - 40 >= int(1.5 * 20)
    assert t_clear.event.previous_code == "SPEED_CAUTION"


def test_flicker_suppressed_between_same_priority():
    m = WarningStateManager(CFG)
    seq = ["SPEED_CAUTION"] * 10 + ["ADVANCE_CAUTION", "SPEED_CAUTION"] * 10
    codes = [d.code for d in drive(m, seq)]
    assert "ADVANCE_CAUTION" not in codes


def test_high_priority_preempts_medium():
    m = WarningStateManager(CFG)
    codes = [d.code for d in drive(m, ["ADVANCE_CAUTION"] * 10 + ["CROSSING_OCCUPIED"] * 3)]
    assert codes[-1] == "CROSSING_OCCUPIED"


# --- message safety -------------------------------------------------------------
def test_messages_are_safe_and_short():
    for code, r in WARNING_RULES.items():
        validate_message(r.message)
        validate_message(r.short_message)
        assert not re.search(r"\bSAFE\b", r.message.upper())  # "STOP SAFELY" ok, "SAFE ..." claims not
        assert len(r.short_message) <= 32


def test_forbidden_instruction_rejected():
    for phrase in FORBIDDEN_PHRASES:
        with pytest.raises(ValueError):
            MessageBuilder({"CLEAR": f"{phrase} PLEASE"})


def test_message_override_is_ascii():
    mb = MessageBuilder({"ADVANCE_CAUTION": "PEDESTRIAN AHEAD – SLOW"})
    assert mb.message("ADVANCE_CAUTION") == "PEDESTRIAN AHEAD - SLOW"
