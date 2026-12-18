"""End-to-end checks on the synthetic scenarios (T-07, T-08, T-09, T-10) and geometry/calibration."""
import numpy as np
import pytest

from safecross.geometry.calibration import Calibration
from safecross.pipeline import SafeCrossPipeline
from safecross.simulation import scene
from safecross.simulation.scenarios import frame_objects, s1_waiting, s2_crossing, s3_speeding
from safecross.types import Detection


def run_scenario(sc, config, detections_hook=None):
    rng = np.random.default_rng(1)
    pipe = SafeCrossPipeline(config, (scene.FRAME_W, scene.FRAME_H), detector=None, enable_logging=False,
                             annotate_frames=False)
    results = []
    for f in range(int(sc.duration_s * scene.FPS)):
        objs = frame_objects(sc, f, rng)
        dets = [Detection(o["class_name"], o["confidence"], tuple(o["bbox_xyxy"])) for o in objs if o["detected"]]
        if detections_hook:
            dets = detections_hook(f, dets)
        results.append(pipe.process(None, f, f / scene.FPS, detections=dets))
    return pipe, results


def codes(pipe):
    return [e.warning_code for e in pipe.stats.events]


def test_t07_s1_waiting_advance_caution(config):
    pipe, _ = run_scenario(s1_waiting(), config)
    c = codes(pipe)
    assert "ADVANCE_CAUTION" in c and "CROSSING_OCCUPIED" not in c and c[-1] in ("CLEAR", "IDLE")


def test_t08_s2_crossing_high_priority(config):
    pipe, results = run_scenario(s2_crossing(), config)
    assert "CROSSING_OCCUPIED" in codes(pipe)
    assert any(r.risk.level == "HIGH" for r in results)
    for r in results:  # no pedestrian-directed or "safe" instruction is ever shown
        assert "SAFE TO CROSS" not in r.warning.message and "RUN" not in r.warning.message.split()


def test_t09_s3_speeding_speed_caution(config):
    pipe, _ = run_scenario(s3_speeding(), config)
    c = codes(pipe)
    assert "SPEED_CAUTION" in c and "CROSSING_OCCUPIED" not in c and "CLEAR" in c


def test_t10_uncalibrated_never_reports_units(config):
    config.calibration = dict(config.calibration, enabled=False)
    pipe, results = run_scenario(s2_crossing(), config)
    for r in results:
        assert not r.calibration_valid
        for v in r.vehicles:
            assert v.speed_kmh is None and v.distance_m is None and not v.measurement_valid
    assert "SPEED_CAUTION" not in codes(pipe)


def test_speed_estimate_close_to_truth(config):
    pipe, results = run_scenario(s3_speeding(), config)
    speeds = [v.speed_kmh for r in results[40:60] for v in r.vehicles if v.measurement_valid]
    assert speeds, "expected valid speed estimates"
    assert abs(np.median(speeds) - 60.0) < 5.0


def test_detector_exception_does_not_crash(config):
    class Broken:
        simulation = False

        def detect(self, frame, idx):
            raise RuntimeError("model crashed")

    pipe = SafeCrossPipeline(config, (scene.FRAME_W, scene.FRAME_H), detector=Broken(), enable_logging=False,
                             annotate_frames=False)
    r = pipe.process(np.zeros((scene.FRAME_H, scene.FRAME_W, 3), np.uint8), 0, 0.0)
    assert r.pedestrian.state == "UNKNOWN" and pipe.detector_error


def test_calibration_recovers_ground_truth():
    cal = Calibration.from_dict(scene.calibration_config(), (scene.FRAME_W, scene.FRAME_H))
    assert cal.valid and cal.reprojection_error_m < 0.01  # image points are rounded to 0.1 px
    for x, y in [(1, 10), (5, 35), (3.5, 55)]:
        gx, gy = cal.image_to_ground(scene.to_image(x, y))
        assert gx == pytest.approx(x, abs=0.02) and gy == pytest.approx(y, abs=0.05)


def test_calibration_scales_with_frame_size():
    cal = Calibration.from_dict(scene.calibration_config(), (640, 360))
    px = scene.to_image(5, 30)
    gx, gy = cal.image_to_ground((px[0] / 2, px[1] / 2))
    assert gy == pytest.approx(30, abs=0.05)


def test_degenerate_calibration_is_invalid():
    cal = Calibration.from_points([[0, 0], [1, 1], [2, 2], [3, 3]], [[0, 0], [1, 1], [2, 2], [3, 3]])
    assert not cal.valid
    assert Calibration.from_dict({"enabled": False}).describe().startswith("UNCALIBRATED")


def test_rider_with_undetected_motorcycle_is_treated_as_vehicle(config):
    """S3 with every motorcycle box relabelled 'person' (motorcycle missed, rider detected):
    the fast 'person' on the road must still produce SPEED_CAUTION, not a pedestrian state."""
    def as_person(f, dets):
        return [Detection("person", d.confidence, d.bbox_xyxy) if d.class_name == "motorcycle" else d for d in dets]

    pipe, results = run_scenario(s3_speeding(), config, as_person)
    assert "SPEED_CAUTION" in codes(pipe)
    early = [r for r in results if r.video_time_s < 3.0]   # riders still upstream of the crossing
    assert all(r.pedestrian.state == "CLEAR" for r in early)


def test_slow_person_outside_crossing_stays_pedestrian(config):
    pipe, results = run_scenario(s1_waiting(), config)
    assert any(r.pedestrian.state == "WAITING" for r in results)
    assert not pipe._rider_ids          # a walking pedestrian is never re-labelled as a rider
