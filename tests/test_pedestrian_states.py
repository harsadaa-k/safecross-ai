"""T-03/T-04/T-05: tracking + pedestrian state transitions with temporal confirmation."""
from safecross.pedestrian.state_estimator import PedestrianStateEstimator
from safecross.simulation import scene
from safecross.tracking.tracker import Tracker
from safecross.types import Detection

FPS = 20.0


def person_det(x, y):
    return Detection("person", 0.9, scene.object_bbox("person", x, y))


def run(path, est=None, tracker=None, drop=lambda i: False):
    """path: list of ground (x, y) per frame or None for 'not visible'."""
    tracker = tracker or Tracker(min_hits=3, max_lost_frames=12)
    est = est or PedestrianStateEstimator(scene_zones(), confirm_frames=3, entering_window_s=1.0, exiting_hold_s=1.5,
                                          occlusion_hold_s=2.0)
    states, ids = [], []
    for i, p in enumerate(path):
        t = i / FPS
        dets = [] if (p is None or drop(i)) else [person_det(*p)]
        tracks = tracker.update(dets, t)
        ids.extend(tr.track_id for tr in tracks)
        states.append(est.update(tracks, t, (scene.FRAME_W, scene.FRAME_H)).state)
    return states, ids


def scene_zones():
    from safecross.geometry.zones import CrossingZones

    return CrossingZones.from_dict(scene.zones_config(), (scene.FRAME_W, scene.FRAME_H))


def walk(a, b, speed=1.3):
    (x0, y0), (x1, y1) = a, b
    d = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5
    n = max(1, int(d / speed * FPS))
    return [(x0 + (x1 - x0) * k / n, y0 + (y1 - y0) * k / n) for k in range(n + 1)]


def test_track_id_persists_while_visible():
    _, ids = run(walk((-1.0, 5.0), (8.5, 5.0)))
    assert len(set(ids)) == 1


def test_waiting_then_entering_then_crossing():
    path = [(-1.0, 5.0)] * 30 + walk((-1.0, 5.0), (3.5, 5.0))
    states, _ = run(path)
    assert "WAITING" in states
    first_enter = states.index("ENTERING")
    assert "CROSSING" in states[first_enter:]
    assert states.index("WAITING") < first_enter


def test_state_change_requires_confirmation():
    # A single-frame excursion into the crossing must not change state.
    path = [(-1.0, 5.0)] * 20 + [(0.5, 5.0)] + [(-1.0, 5.0)] * 20
    states, _ = run(path)
    assert "ENTERING" not in states and "CROSSING" not in states


def test_exit_goes_to_exiting_then_clear_without_flicker():
    path = walk((-1.0, 5.0), (8.3, 5.0)) + walk((8.3, 5.0), (9.3, 20.0))
    states, _ = run(path)
    assert "EXITING" in states
    after = states[states.index("EXITING"):]
    assert "CROSSING" not in after and "ENTERING" not in after  # no flicker back
    assert states[-1] == "CLEAR"


def test_occlusion_inside_crossing_never_reports_clear():
    path = walk((-1.0, 5.0), (3.5, 5.0)) + [None] * 30 + walk((3.5, 5.0), (8.5, 5.0))
    states, _ = run(path)
    occluded = states[len(walk((-1.0, 5.0), (3.5, 5.0))): len(walk((-1.0, 5.0), (3.5, 5.0))) + 30]
    assert "CLEAR" not in occluded
    assert "UNKNOWN" in occluded or "CROSSING" in occluded


def test_brief_missed_detections_do_not_flicker():
    path = walk((-1.0, 5.0), (8.3, 5.0))
    states, ids = run(path, drop=lambda i: i % 7 == 0)
    first = states.index("ENTERING")
    last = len(states) - 1 - states[::-1].index("CROSSING")
    assert all(s in ("ENTERING", "CROSSING") for s in states[first:last + 1])
    assert len(set(ids)) == 1


def test_crossing_not_fully_visible_is_unknown_not_clear():
    from safecross.geometry.zones import CrossingZones

    z = scene.zones_config()
    z["crossing"][0][1] = scene.FRAME_H + 50
    est = PedestrianStateEstimator(CrossingZones.from_dict(z, (scene.FRAME_W, scene.FRAME_H)))
    s = est.update([], 0.0, (scene.FRAME_W, scene.FRAME_H)).state
    assert s == "UNKNOWN"


def test_detector_failure_is_unknown():
    est = PedestrianStateEstimator(scene_zones())
    assert est.update([], 0.0, (scene.FRAME_W, scene.FRAME_H), detector_ok=False).state == "UNKNOWN"
