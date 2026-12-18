"""Rider suppression and zoom-region helpers (no YOLO model needed)."""
from safecross.detection.class_filter import suppress_riders
from safecross.detection.detector import _merge, zoom_regions_for
from safecross.types import Detection


def test_rider_on_motorcycle_is_not_a_pedestrian():
    moto = Detection("motorcycle", 0.8, (100, 140, 160, 220))
    rider = Detection("person", 0.8, (105, 100, 155, 190))        # feet on the footrest, above moto bottom
    assert [d.class_name for d in suppress_riders([moto, rider])] == ["motorcycle"]


def test_pedestrian_beside_motorcycle_is_kept():
    moto = Detection("motorcycle", 0.8, (100, 140, 160, 220))
    walker = Detection("person", 0.8, (170, 120, 200, 221))       # separate, feet on the ground
    near = Detection("person", 0.8, (140, 120, 175, 221))         # overlapping, feet at ground level
    kept = suppress_riders([moto, walker, near])
    assert walker in kept and near in kept


def test_person_without_motorcycle_is_kept():
    p = Detection("person", 0.9, (0, 0, 10, 30))
    assert suppress_riders([p]) == [p]


def test_merge_removes_duplicates_from_overlapping_passes():
    a = Detection("person", 0.9, (10, 10, 30, 60))
    b = Detection("person", 0.6, (11, 11, 31, 61))
    c = Detection("motorcycle", 0.6, (11, 11, 31, 61))
    out = _merge([a, b, c], 0.5)
    assert a in out and b not in out and c in out


def test_zoom_region_from_crossing():
    zones = {"frame_size": [1280, 720], "crossing": [[400, 400], [700, 400], [700, 420], [400, 420]],
             "waiting_areas": {}, "approach_area": [[400, 420], [700, 420], [700, 719], [400, 719]]}
    assert zoom_regions_for({"zoom_crossing": False}, zones, (1280, 720)) == []
    (x1, y1, x2, y2), = zoom_regions_for({"zoom_crossing": True, "zoom_padding": 2.0}, zones, (1280, 720))
    assert (x1, y1, x2, y2) == (380, 360, 720, 460)
    assert zoom_regions_for({"zoom_regions": [[1, 2, 3, 4]]}, zones, (1280, 720)) == [(1, 2, 3, 4)]
