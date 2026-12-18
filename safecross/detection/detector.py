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
from typing import Dict, List, Optional

import numpy as np

from ..config import resolve_path
from ..types import Detection
from .class_filter import ClassFilter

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
                 device: str = "cpu", class_map: Optional[Dict[str, str]] = None):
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
        names = self.model.names
        wanted = set(self.filter.class_map)
        self.class_ids = [i for i, n in names.items() if n in wanted]
        missing = wanted - set(names.values())
        if missing:
            raise DetectorError(f"Model does not provide classes: {sorted(missing)}")

    def detect(self, frame: np.ndarray, frame_index: int) -> List[Detection]:
        res = self.model.predict(frame, conf=self.confidence, iou=self.iou, imgsz=self.image_size,
                                 device=self.device, classes=self.class_ids, verbose=False)[0]
        names = res.names
        dets: List[Detection] = []
        if res.boxes is not None and len(res.boxes):
            xyxy = res.boxes.xyxy.cpu().numpy()
            conf = res.boxes.conf.cpu().numpy()
            cls = res.boxes.cls.cpu().numpy().astype(int)
            for b, c, k in zip(xyxy, conf, cls):
                dets.append(Detection(names[int(k)], float(c), tuple(float(v) for v in b)))
        return self.filter.apply(dets)

    def describe(self) -> str:
        return f"Ultralytics YOLO ({Path(self.weights).name}, conf>={self.confidence}, imgsz={self.image_size}, {self.device})"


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


def create_detector(cfg: Dict, video_source, frame_size=None) -> BaseDetector:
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
    )
