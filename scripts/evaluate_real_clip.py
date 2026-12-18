"""Score SafeCross on a real clip against a hand-labelled timeline (T-02 / T-08 on real footage).

The labels are coarse, made by eye from one frame per second (see docs/real_footage_test.md):
    python scripts/evaluate_real_clip.py --source <clip> --zones <zones.json> --calibration <cal.json> \
        --labels <labels.json> [--zoom-crossing]
labels.json: {"occupied": [[t0, t1], ...], "waiting": [[t0, t1], ...], "tolerance_s": 0.7}
Frames within tolerance_s of a label boundary are not scored (the labels are only 1 s resolution).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from safecross.config import load_config  # noqa: E402
from safecross.pipeline import run_video  # noqa: E402

OCCUPIED = {"CROSSING", "ENTERING"}


def inside(t, spans):
    return any(a <= t <= b for a, b in spans)


def near_edge(t, spans, tol):
    return any(abs(t - a) < tol or abs(t - b) < tol for a, b in spans)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--source", required=True)
    ap.add_argument("--zones", required=True)
    ap.add_argument("--calibration", required=True)
    ap.add_argument("--labels", required=True)
    ap.add_argument("--zoom-crossing", action="store_true")
    a = ap.parse_args()
    lab = json.loads(Path(a.labels).read_text(encoding="utf-8"))
    tol = float(lab.get("tolerance_s", 0.7))
    cfg = load_config(zones_path=a.zones, calibration_path=a.calibration)
    cfg.settings["detector"].update(type="yolo", zoom_crossing=a.zoom_crossing)
    rows = []
    run_video(a.source, cfg, on_result=lambda r: rows.append((r.video_time_s, r.pedestrian.state, r.warning.code,
                                                              [round(v.speed_kmh) for v in r.vehicles
                                                               if v.measurement_valid and v.approaching])),
              realtime=False)
    scored = [(t, s) for t, s, _, _ in rows if not near_edge(t, lab["occupied"], tol)]
    occ_gt = [s for t, s in scored if inside(t, lab["occupied"])]
    free_gt = [s for t, s in scored if not inside(t, lab["occupied"])]
    first_occ = next((t for t, s, _, _ in rows if s in OCCUPIED and inside(t, lab["occupied"])), None)
    speeds = sorted(v for *_, vs in rows for v in vs)
    res = {
        "frames": len(rows),
        "occupied_recall": round(sum(s in OCCUPIED for s in occ_gt) / max(1, len(occ_gt)), 3),
        "occupied_or_unknown_when_occupied": round(sum(s in OCCUPIED | {"UNKNOWN"} for s in occ_gt) / max(1, len(occ_gt)), 3),
        "false_occupied_rate": round(sum(s in OCCUPIED for s in free_gt) / max(1, len(free_gt)), 3),
        "first_occupied_detection_s": first_occ,
        "labelled_occupied_from_s": lab["occupied"][0][0],
        "warning_when_occupied": sorted({c for t, _, c, _ in rows if inside(t, lab["occupied"])
                                         and not near_edge(t, lab["occupied"], tol)}),
        "warning_codes_seen": sorted({c for _, _, c, _ in rows}),
        "approaching_speed_kmh_p10_p50_p90": [speeds[int(len(speeds) * q)] for q in (0.1, 0.5, 0.9)] if speeds else None,
        "zoom_crossing": a.zoom_crossing,
    }
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
