"""Frame iteration with optional resizing and real-time pacing."""
from __future__ import annotations

import time
from typing import Iterator, Optional

import cv2

from .source import FramePacket, VideoSource


class FrameManager:
    def __init__(self, source: VideoSource, process_width: Optional[int] = None, realtime: bool = False,
                 drop_late_frames: bool = False):
        self.source = source
        self.process_width = process_width
        self.realtime = realtime and not source.is_camera
        # When processing is slower than the video (e.g. YOLO on CPU), skip frames to stay in real time.
        self.drop_late_frames = drop_late_frames
        self.dropped = 0
        self._wall0: Optional[float] = None

    @property
    def output_size(self):
        w, h = self.source.frame_size
        if self.process_width and w and self.process_width != w:
            return self.process_width, int(round(h * self.process_width / w))
        return w, h

    def _resize(self, pkt: FramePacket) -> FramePacket:
        size = self.output_size
        if size != tuple(pkt.frame.shape[1::-1]):
            pkt.frame = cv2.resize(pkt.frame, size, interpolation=cv2.INTER_AREA)
        return pkt

    def frames(self) -> Iterator[FramePacket]:
        while True:
            pkt = self.source.read()
            if pkt is None:
                return
            if self.realtime:
                if self._wall0 is None:
                    self._wall0 = time.monotonic() - pkt.timestamp_s
                delay = self._wall0 + pkt.timestamp_s - time.monotonic()
                if delay > 0:
                    time.sleep(min(delay, 0.5))
                elif self.drop_late_frames and -delay > 1.0 / max(self.source.fps, 1.0):
                    self.dropped += 1
                    continue
            yield self._resize(pkt)
