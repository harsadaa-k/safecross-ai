"""Keep only the road-user classes SafeCross reasons about (FR-02)."""
from __future__ import annotations

from typing import Dict, Iterable, List, Optional

from ..types import Detection

DEFAULT_CLASS_MAP: Dict[str, str] = {"person": "person", "motorcycle": "motorcycle"}


class ClassFilter:
    def __init__(self, class_map: Optional[Dict[str, str]] = None, min_confidence: float = 0.0):
        self.class_map = dict(class_map or DEFAULT_CLASS_MAP)
        self.min_confidence = float(min_confidence)

    def map_label(self, label: str) -> Optional[str]:
        return self.class_map.get(label)

    def apply(self, detections: Iterable[Detection]) -> List[Detection]:
        out = []
        for d in detections:
            mapped = self.map_label(d.class_name)
            if mapped is None or d.confidence < self.min_confidence:
                continue
            out.append(Detection(mapped, d.confidence, tuple(d.bbox_xyxy)))
        return out


def suppress_riders(detections: List[Detection], min_overlap: float = 0.25) -> List[Detection]:
    """Drop ``person`` boxes that are riders of a detected motorcycle.

    COCO detectors return a rider as a person *and* a motorcycle. Counting the rider as a
    pedestrian would put a "pedestrian" in the road and confuse the crossing state. A person is
    treated as a rider when their box overlaps a motorcycle box by at least ``min_overlap`` of the
    person's area and their feet (bottom-centre) are above the motorcycle's bottom edge, i.e. on
    the vehicle rather than on the ground beside it. Riders whose motorcycle is not detected
    remain persons; this is a documented limitation.
    """
    motos = [d.bbox_xyxy for d in detections if d.class_name == "motorcycle"]
    if not motos:
        return list(detections)
    out = []
    for d in detections:
        if d.class_name == "person":
            x1, y1, x2, y2 = d.bbox_xyxy
            area = max(1e-6, (x2 - x1) * (y2 - y1))
            fx = (x1 + x2) / 2
            rider = False
            for mx1, my1, mx2, my2 in motos:
                iw = max(0.0, min(x2, mx2) - max(x1, mx1))
                ih = max(0.0, min(y2, my2) - max(y1, my1))
                feet_on_vehicle = mx1 <= fx <= mx2 and y2 < my2 - 0.1 * (my2 - my1)
                if iw * ih / area >= min_overlap and feet_on_vehicle:
                    rider = True
                    break
            if rider:
                continue
        out.append(d)
    return out
