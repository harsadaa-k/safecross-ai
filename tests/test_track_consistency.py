"""Guards against track mix-ups producing false speeds (scooter-queue problem on real footage)."""
from safecross.geometry.calibration import Calibration
from safecross.geometry.distance import CrossingGeometry
from safecross.geometry.zones import CrossingZones
from safecross.simulation import scene
from safecross.tracking.tracker import Tracker
from safecross.types import Detection, Track, TrackPoint
from safecross.vehicle.motion_estimator import VehicleMotionEstimator


def box(cx, bottom, w=30, h=40):
    return (cx - w / 2, bottom - h, cx + w / 2, bottom)


def test_small_track_does_not_jump_to_a_distant_neighbour():
    """A 30 px scooter must not be handed a detection 100 px away after a short miss."""
    trk = Tracker(min_hits=1)
    for f in range(5):
        trk.update([Detection("motorcycle", 0.9, box(400, 500 - f))], f / 30)
    tid = trk.tracks[0].track_id
    trk.update([], 5 / 30)                                   # one missed frame
    out = trk.update([Detection("motorcycle", 0.9, box(500, 480))], 6 / 30)
    assert all(t.track_id != tid or t.foot_px[0] == 400 for t in out)
    assert len(trk.tracks) == 2                              # the far box got its own new track


def test_fast_object_is_followed_with_prediction():
    """A box moving 25 px/frame (most of its width) stays one track thanks to the motion prediction."""
    trk = Tracker(min_hits=1)
    for f in range(10):
        trk.update([Detection("motorcycle", 0.9, box(200 + 25 * f, 600))], f / 30)
    assert len(trk.tracks) == 1 and trk.tracks[0].hits == 10


def test_box_size_change_blocks_association():
    trk = Tracker(min_hits=1)
    for f in range(3):
        trk.update([Detection("motorcycle", 0.9, box(400, 500, 30, 40))], f / 30)
    trk.update([Detection("motorcycle", 0.9, box(405, 500, 90, 120))], 3 / 30)   # 9x the area
    assert len(trk.tracks) == 2


def make_estimator(config):
    size = (scene.FRAME_W, scene.FRAME_H)
    geo = CrossingGeometry(CrossingZones.from_dict(config.zones, size), Calibration.from_dict(config.calibration, size))
    return VehicleMotionEstimator(geo, config.risk["thresholds"], config.risk["measurement"])


def track_from(points, tid=1):
    """points: list of (t, foot_x, foot_y, box_h)."""
    hist = [TrackPoint(t, (x, y - h / 2), (x, y), (x - 10, y - h, x + 10, y)) for t, x, y, h in points]
    last = hist[-1]
    return Track(tid, "motorcycle", last.bbox_xyxy, last.centroid_px, last.foot_px, last.timestamp_s, 0.9,
                 hits=len(hist), confirmed=True, history=hist)


def test_jump_in_history_restarts_measurement(config):
    est = make_estimator(config)
    pts = [(f / 20, 640, 300 + 2 * f, 30) for f in range(15)]            # smooth approach
    pts += [(15 / 20, 700, 380, 30), (16 / 20, 700, 382, 30)]           # swapped to another object
    v = est.estimate(track_from(pts), pts[-1][0], (scene.FRAME_W, scene.FRAME_H))
    assert not v.measurement_valid and "re-acquired" in v.invalid_reason


def test_smooth_history_gives_a_speed(config):
    est = make_estimator(config)
    pts = [(f / 20, 640, 300 + 2 * f, 30) for f in range(17)]
    v = est.estimate(track_from(pts), pts[-1][0], (scene.FRAME_W, scene.FRAME_H))
    assert v.measurement_valid and v.speed_kmh is not None


def test_physically_impossible_speed_change_is_not_shown(config):
    est = make_estimator(config)
    assert est._physically_consistent(1, 1.00, 5.0)
    assert est._physically_consistent(1, 1.05, 5.3)        # +0.3 m/s in 50 ms: fine
    assert not est._physically_consistent(1, 1.10, 9.0)    # +3.7 m/s in 50 ms = 74 m/s2
    assert est._physically_consistent(1, 1.70, 9.0)        # previous estimate too old: re-measured afresh
