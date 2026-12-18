"""Event logging (FR-12).

Writes one JSON object per warning-state change to ``outputs/<prefix>_<run>.jsonl``
(and optionally a CSV). Records contain timestamps, codes, risk level, reasons
and measured values only - no images, faces or identities.
"""
from __future__ import annotations

import csv
import json
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Deque, Dict, List, Optional

from ..config import resolve_path
from ..types import WarningEvent

CSV_FIELDS = ["event_id", "timestamp", "video_time_s", "source", "simulation", "warning_code", "previous_code",
              "priority", "risk_level", "scenario", "pedestrian_state", "message", "reason", "vehicle_track_id",
              "speed_kmh", "distance_m", "stopping_distance_m", "stopping_margin_m", "measurement_valid",
              "latency_ms", "latency_video_s"]


def flatten_event(event: WarningEvent, source: str = "", simulation: bool = False) -> Dict:
    d = event.to_dict()
    veh = d.pop("vehicle", None) or {}
    d["source"] = source
    d["simulation"] = simulation
    d["vehicle_track_id"] = veh.get("track_id")
    for k in ("speed_kmh", "distance_m", "stopping_distance_m", "stopping_margin_m", "measurement_valid"):
        d[k] = veh.get(k)
    return d


class EventLogger:
    def __init__(self, output_dir: str | Path = "outputs", prefix: str = "events", write_csv: bool = True,
                 run_name: Optional[str] = None, memory_size: int = 500, enabled: bool = True):
        self.enabled = enabled
        self.dir = resolve_path(output_dir)
        stamp = run_name or datetime.now().strftime("%Y%m%d_%H%M%S")
        self.jsonl_path = self.dir / f"{prefix}_{stamp}.jsonl"
        self.csv_path = self.dir / f"{prefix}_{stamp}.csv" if write_csv else None
        self.recent: Deque[Dict] = deque(maxlen=memory_size)
        self._csv_header_written = False
        if enabled:
            self.dir.mkdir(parents=True, exist_ok=True)

    def log(self, event: WarningEvent, source: str = "", simulation: bool = False) -> Dict:
        row = flatten_event(event, source, simulation)
        self.recent.appendleft(row)
        if not self.enabled:
            return row
        with open(self.jsonl_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row) + "\n")
        if self.csv_path is not None:
            new = not self.csv_path.exists()
            with open(self.csv_path, "a", newline="", encoding="utf-8") as fh:
                w = csv.DictWriter(fh, fieldnames=CSV_FIELDS, extrasaction="ignore")
                if new:
                    w.writeheader()
                w.writerow(row)
        return row


def list_event_logs(output_dir: str | Path = "outputs", prefix: str = "events") -> List[Path]:
    d = resolve_path(output_dir)
    return sorted(d.glob(f"{prefix}_*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)


def read_event_log(path: str | Path) -> List[Dict]:
    rows = []
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    return rows
