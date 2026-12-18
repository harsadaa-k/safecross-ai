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
