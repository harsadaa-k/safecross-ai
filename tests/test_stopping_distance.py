import pytest

from safecross.risk.stopping_distance import StoppingModel, stopping_distance, stopping_margin
from safecross.vehicle.speed_estimator import estimate_speed, kmh, mps


def test_stopping_distance_formula():
    # d = v*t + v^2/(2a): 10 m/s, 1.5 s, 5 m/s^2 -> 15 + 10 = 25 m
    assert stopping_distance(10.0, 1.5, 5.0) == pytest.approx(25.0)


def test_zero_speed_needs_no_distance():
    assert stopping_distance(0.0, 1.5, 4.5) == 0.0


def test_invalid_inputs_rejected():
    with pytest.raises(ValueError):
        stopping_distance(-1, 1.5, 4.5)
    with pytest.raises(ValueError):
        stopping_distance(10, 1.5, 0)


def test_wet_road_factor_increases_stopping_distance():
    dry = StoppingModel(road_condition_factor=1.0).stopping_distance(mps(40))
    wet = StoppingModel(road_condition_factor=0.6).stopping_distance(mps(40))
    assert wet > dry


def test_margin_includes_buffer_and_uncertainty():
    assert stopping_margin(50.0, 30.0, 3.0, 0.1) == pytest.approx(50 - 30 - 3 - 5)


def test_model_margin_sign():
    m = StoppingModel(reaction_time_s=1.5, deceleration_mps2=4.5, safety_buffer_m=3.0, uncertainty_fraction=0.1)
    assert m.margin(80.0, mps(30)) > 0       # slow and far
    assert m.margin(15.0, mps(50)) < 0       # fast and near


def test_unit_conversion_roundtrip():
    assert kmh(mps(42.0)) == pytest.approx(42.0)


def test_speed_from_constant_motion():
    ts = [i * 0.05 for i in range(20)]
    pts = [(1.0, 50 - 10.0 * t) for t in ts]  # 10 m/s
    est = estimate_speed(ts, pts, min_samples=6, min_span_s=0.4)
    assert est.speed_mps == pytest.approx(10.0, rel=1e-6)
    assert est.speed_kmh == pytest.approx(36.0, rel=1e-6)


def test_speed_needs_enough_history():
    assert estimate_speed([0, 0.05], [(0, 0), (0, 1)], min_samples=6) is None
    ts = [i * 0.01 for i in range(10)]
    assert estimate_speed(ts, [(0, t) for t in ts], min_samples=6, min_span_s=0.4) is None
