"""Video input (FR-01): local files and live cameras, with clear error reporting."""
from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Tuple, Union

import cv2
import numpy as np

from ..config import resolve_path

SUPPORTED_EXTENSIONS = {".mp4", ".avi", ".mov", ".mkv", ".m4v", ".webm", ".mpg", ".mpeg", ".wmv"}


class VideoSourceError(RuntimeError):
    """Raised for missing files, unsupported codecs or unavailable cameras."""


@dataclass
class FramePacket:
    frame_index: int
    timestamp_s: float          # video-relative seconds (files) / seconds since start (camera)
    frame: np.ndarray


class VideoSource:
    def __init__(self, source: Union[str, int, Path], max_read_failures: int = 30):
        self.source = source
        self.is_camera = isinstance(source, int) or (isinstance(source, str) and source.strip().isdigit())
        self.max_read_failures = max_read_failures
        self.cap: Optional[cv2.VideoCapture] = None
        self.fps = 0.0
        self.frame_count = 0
        self.frame_size: Tuple[int, int] = (0, 0)
        self._index = -1
        self._t0 = 0.0
        self._failures = 0
        self.ended = False
        self.disconnected = False

    def open(self) -> "VideoSource":
        if self.is_camera:
            idx = int(self.source)
            cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW) if hasattr(cv2, "CAP_DSHOW") else cv2.VideoCapture(idx)
            if not cap.isOpened():
                cap = cv2.VideoCapture(idx)
            if not cap.isOpened():
                raise VideoSourceError(f"Camera {idx} could not be opened (not connected or in use).")
        else:
            path = resolve_path(str(self.source))
            if not path.exists():
                raise VideoSourceError(f"Video file not found: {path}")
            if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
                raise VideoSourceError(f"Unsupported video format '{path.suffix}'. Supported: {sorted(SUPPORTED_EXTENSIONS)}")
            cap = cv2.VideoCapture(str(path))
            if not cap.isOpened():
                raise VideoSourceError(f"Could not open {path.name}: unsupported codec or corrupt file.")
            ok, probe = cap.read()
            if not ok or probe is None:
                cap.release()
                raise VideoSourceError(f"Could not decode frames from {path.name}: unsupported codec or empty file.")
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            self.source = str(path)
        self.cap = cap
        self.fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        if not self.fps or self.fps != self.fps or self.fps > 240:
            self.fps = 30.0 if self.is_camera else 25.0
        self.frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0) if not self.is_camera else 0
        self.frame_size = (int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)))
        self._t0 = time.monotonic()
        return self

    def read(self) -> Optional[FramePacket]:
        """Return the next frame, or None at end-of-video / after camera disconnect."""
        if self.cap is None:
            raise VideoSourceError("Video source is not open")
        while True:
            ok, frame = self.cap.read()
            if ok and frame is not None:
                self._failures = 0
                self._index += 1
                ts = (time.monotonic() - self._t0) if self.is_camera else self._index / self.fps
                return FramePacket(self._index, ts, frame)
            if not self.is_camera:
                self.ended = True
                return None
            self._failures += 1
            if self._failures >= self.max_read_failures:
                self.disconnected = True
                return None
            time.sleep(0.02)

    def release(self) -> None:
        if self.cap is not None:
            self.cap.release()
            self.cap = None

    def __enter__(self):
        return self.open()

    def __exit__(self, *exc):
        self.release()

    @property
    def name(self) -> str:
        return f"camera {self.source}" if self.is_camera else Path(str(self.source)).name


def read_first_frame(source: Union[str, int]) -> np.ndarray:
    with VideoSource(source) as vs:
        pkt = vs.read()
        if pkt is None:
            raise VideoSourceError("No frames could be read")
        return pkt.frame
