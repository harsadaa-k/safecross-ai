"""Object detection backends (FR-02).

* ``YoloDetector`` - Ultralytics YOLO (default ``yolov8n.pt``, COCO-trained),
  used for real footage. Model details are documented in ``models/README.md``.
* ``AnnotationDetector`` - replays ground-truth boxes stored next to the
  synthetic scenario clips (``data/annotations/<clip>.json``). It exists so the
  scenarios S1-S3 can be demonstrated and regression-tested deterministically;
  results produced with it are always flagged as SIMULATION in the UI and logs.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

from ..config import resolve_path
from ..types import Detection
from .class_filter import ClassFilter, suppress_riders

log = logging.getLogger(__name__)


class DetectorError(RuntimeError):
    pass


class BaseDetector:
    name = "base"
    simulation = False

    def detect(self, frame: np.ndarray, frame_index: int) -> List[Detection]:  # pragma: no cover - interface
        raise NotImplementedError

    def describe(self) -> str:
        return self.name


class YoloDetector(BaseDetector):
    name = "yolo"

    def __init__(self, model: str = "yolov8n.pt", confidence: float = 0.35, iou: float = 0.5, image_size: int = 640,
                 device: str = "cpu", class_map: Optional[Dict[str, str]] = None,
                 zoom_regions: Optional[List[Tuple[int, int, int, int]]] = None, suppress_rider_persons: bool = True):
        try:
            from ultralytics import YOLO  # imported lazily: heavy dependency
        except ImportError as exc:  # pragma: no cover - environment dependent
            raise DetectorError("ultralytics is not installed; run `pip install -r requirements.txt`") from exc
        model_path = resolve_path(model)
        if not model_path.exists():
            # Official Ultralytics release asset -> download into models/ (see models/README.md).
            try:
                from ultralytics.utils.downloads import attempt_download_asset

                model_path.parent.mkdir(parents=True, exist_ok=True)
                attempt_download_asset(str(model_path))
            except Exception as exc:  # pragma: no cover - network dependent
                log.warning("Automatic model download failed: %s", exc)
        weights = str(model_path) if model_path.exists() else Path(model).name
        try:
            self.model = YOLO(weights)
        except Exception as exc:  # pragma: no cover - network/env dependent
            raise DetectorError(f"Could not load YOLO model '{weights}': {exc}") from exc
        self.weights = weights
        self.confidence = confidence
        self.iou = iou
        self.image_size = image_size
        self.device = device
        self.filter = ClassFilter(class_map, min_confidence=confidence)
        self.zoom_regions = [tuple(int(v) for v in r) for r in (zoom_regions or [])]
        self.suppress_rider_persons = suppress_rider_persons
        names = self.model.names
        wanted = set(self.filter.class_map)
        self.class_ids = [i for i, n in names.items() if n in wanted]
        missing = wanted - set(names.values())
        if missing:
            raise DetectorError(f"Model does not provide classes: {sorted(missing)}")

    def _predict(self, img: np.ndarray, dx: int = 0, dy: int = 0) -> List[Detection]:
        res = self.model.predict(img, conf=self.confidence, iou=self.iou, imgsz=self.image_size,
                                 device=self.device, classes=self.class_ids, verbose=False)[0]
        dets: List[Detection] = []
        if res.boxes is not None and len(res.boxes):
            xyxy = res.boxes.xyxy.cpu().numpy()
            conf = res.boxes.conf.cpu().numpy()
            cls = res.boxes.cls.cpu().numpy().astype(int)
            for b, c, k in zip(xyxy, conf, cls):
                dets.append(Detection(res.names[int(k)], float(c),
                                      (float(b[0]) + dx, float(b[1]) + dy, float(b[2]) + dx, float(b[3]) + dy)))
        return dets

    def detect(self, frame: np.ndarray, frame_index: int) -> List[Detection]:
        dets = self._predict(frame)
        if self.zoom_regions:
            # Extra passes over enlarged crops (e.g. the crossing band) so small, distant
            # pedestrians and riders are found; boxes are merged with class-wise NMS.
            h, w = frame.shape[:2]
            for x1, y1, x2, y2 in self.zoom_regions:
                x1, y1, x2, y2 = max(0, x1), max(0, y1), min(w, x2), min(h, y2)
                if x2 - x1 >= 16 and y2 - y1 >= 16:
                    dets += self._predict(frame[y1:y2, x1:x2], x1, y1)
            dets = _merge(dets, self.iou)
        dets = self.filter.apply(dets)
        return suppress_riders(dets) if self.suppress_rider_persons else dets

    def describe(self) -> str:
        zoom = f", zoom regions={len(self.zoom_regions)}" if self.zoom_regions else ""
        return (f"Ultralytics YOLO ({Path(self.weights).name}, conf>={self.confidence}, imgsz={self.image_size}, "
                f"{self.device}{zoom})")


def _merge(dets: List[Detection], iou: float) -> List[Detection]:
    """Class-wise non-maximum suppression over detections from several passes."""
    import cv2

    out: List[Detection] = []
    for cls in {d.class_name for d in dets}:
        group = [d for d in dets if d.class_name == cls]
        boxes = [[d.bbox_xyxy[0], d.bbox_xyxy[1], d.bbox_xyxy[2] - d.bbox_xyxy[0], d.bbox_xyxy[3] - d.bbox_xyxy[1]]
                 for d in group]
        keep = cv2.dnn.NMSBoxes(boxes, [d.confidence for d in group], 0.0, iou)
        out += [group[int(i)] for i in np.array(keep).flatten()]
    return out


def zoom_regions_for(cfg: Dict, zones_cfg: Optional[Dict], frame_size) -> List[Tuple[int, int, int, int]]:
    """Explicit ``detector.zoom_regions`` or, with ``zoom_crossing: true``, a box around the
    crossing and waiting areas padded by ``zoom_padding`` x its height (camera-view specific)."""
    if cfg.get("zoom_regions"):
        return [tuple(r) for r in cfg["zoom_regions"]]
    if not cfg.get("zoom_crossing") or not zones_cfg or not frame_size:
        return []
    from ..geometry.zones import CrossingZones

    zones = CrossingZones.from_dict(zones_cfg, frame_size)
    pts = np.vstack([z.polygon for z in zones.all_zones() if z is not zones.approach_area])
    x1, y1 = pts.min(axis=0)
    x2, y2 = pts.max(axis=0)
    pad = float(cfg.get("zoom_padding", 2.0)) * (y2 - y1)
    return [(int(x1 - pad / 2), int(y1 - pad), int(x2 + pad / 2), int(y2 + pad))]


class AnnotationDetector(BaseDetector):
    name = "annotation"
    simulation = True

    def __init__(self, annotation_path: str | Path, class_map: Optional[Dict[str, str]] = None, scale=(1.0, 1.0)):
        path = resolve_path(annotation_path)
        if not path.exists():
            raise DetectorError(f"Annotation file not found: {path}")
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        self.path = path
        self.meta = {k: v for k, v in data.items() if k != "frames"}
        self.filter = ClassFilter(class_map)
        self.scale = scale
        self._frames: Dict[int, List[Detection]] = {}
        for fr in data.get("frames", []):
            dets = []
            for obj in fr.get("objects", []):
                if not obj.get("detected", True):
                    continue  # simulated missed detection
                b = obj["bbox_xyxy"]
                sx, sy = scale
                dets.append(Detection(obj["class_name"], float(obj.get("confidence", 0.9)),
                                      (b[0] * sx, b[1] * sy, b[2] * sx, b[3] * sy)))
            self._frames[int(fr["frame"])] = self.filter.apply(dets)

    def detect(self, frame: np.ndarray, frame_index: int) -> List[Detection]:
        return list(self._frames.get(frame_index, []))

    def describe(self) -> str:
        return f"SIMULATION - ground-truth replay ({self.path.name})"


def annotation_path_for(video_path: str | Path) -> Path:
    return resolve_path("data/annotations") / (Path(str(video_path)).stem + ".json")


def create_detector(cfg: Dict, video_source, frame_size=None, zones_cfg: Optional[Dict] = None) -> BaseDetector:
    """Build the configured detector. ``type: auto`` replays annotations when available."""
    kind = (cfg.get("type") or "auto").lower()
    class_map = cfg.get("class_map")
    ann = annotation_path_for(video_source) if isinstance(video_source, (str, Path)) else None
    if kind == "annotation" or (kind == "auto" and ann is not None and ann.exists()):
        if ann is None or not ann.exists():
            raise DetectorError("detector.type=annotation needs a video file with a matching data/annotations/<name>.json")
        scale = (1.0, 1.0)
        if frame_size:
            with open(ann, "r", encoding="utf-8") as fh:
                src = json.load(fh).get("frame_size")
            if src and tuple(src) != tuple(frame_size):
                scale = (frame_size[0] / src[0], frame_size[1] / src[1])
        return AnnotationDetector(ann, class_map, scale=scale)
    return YoloDetector(
        model=cfg.get("model", "models/yolov8n.pt"),
        confidence=cfg.get("confidence", 0.35),
        iou=cfg.get("iou", 0.5),
        image_size=cfg.get("image_size", 640),
        device=cfg.get("device", "cpu"),
        class_map=class_map,
        zoom_regions=zoom_regions_for(cfg, zones_cfg, frame_size),
        suppress_rider_persons=cfg.get("suppress_rider_persons", True),
    )
