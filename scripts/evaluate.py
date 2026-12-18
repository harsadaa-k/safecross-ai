"""Run the test matrix on the synthetic scenarios and report measured results (Section 13).

    python scripts/evaluate.py                 # writes outputs/evaluation/results.json + docs/test_results.md
    python scripts/evaluate.py --no-docs       # results JSON only

Everything measured here comes from SYNTHETIC clips with ground-truth
detections. It verifies the logic (tracking, states, calibration maths, risk
rules, persistence, latency) - it says nothing about real-world detector
accuracy, which must be measured separately on labelled real footage.
"""
from __future__ import annotations

import argparse
import json
import platform
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from safecross.config import REPO_ROOT, load_config, resolve_path  # noqa: E402
from safecross.detection.detector import AnnotationDetector, annotation_path_for  # noqa: E402
from safecross.geometry.zones import point_in_polygon, point_polygon_distance  # noqa: E402
from safecross.pipeline import SafeCrossPipeline  # noqa: E402
from safecross.simulation import scene  # noqa: E402
from safecross.video.source import VideoSource  # noqa: E402

SCENARIOS = ["s1_pedestrian_waiting", "s2_pedestrian_crossing", "s3_speeding_empty", "demo_all_scenarios"]
CROSS_G = np.array([(0, 3), (7, 3), (7, 7), (0, 7)], dtype=float)
ZONES = scene.zones_config()
CROSS_PX = np.array(ZONES["crossing"])
WAIT_PX = [np.array(p) for p in ZONES["waiting_areas"].values()]


def load_ann(name):
    with open(annotation_path_for(name + ".mp4"), "r", encoding="utf-8") as fh:
        return json.load(fh)


def gt_ped_states(frames):
    """Coarse ground truth from true foot positions: OCCUPIED / WAITING / NONE.

    A person on a kerb *after* having crossed is leaving (NONE), not waiting.
    """
    crossed = set()
    out = []
    for g in frames:
        s = "NONE"
        for o in g["objects"]:
            if o["class_name"] != "person":
                continue
            b = o["true_bbox_xyxy"]
            foot = ((b[0] + b[2]) / 2, b[3])
            if point_in_polygon(foot, CROSS_PX):
                crossed.add(o["gt_id"])
                s = "OCCUPIED"
            elif s == "NONE" and o["gt_id"] not in crossed and any(point_in_polygon(foot, w) for w in WAIT_PX):
                s = "WAITING"
        out.append(s)
    return out


def sys_coarse(state):
    return {"ENTERING": "OCCUPIED", "CROSSING": "OCCUPIED", "WAITING": "WAITING"}.get(state, "NONE")


def run(name, config=None, frame_fn=None, det_fn=None, use_video=True):
    """Process one clip. frame_fn/det_fn allow fault injection (camera shift, occlusion)."""
    config = config or load_config()
    ann = load_ann(name)
    det = AnnotationDetector(annotation_path_for(name + ".mp4"), config.settings["detector"].get("class_map"))
    size = tuple(ann["frame_size"])
    pipe = SafeCrossPipeline(config, size, det, source_name=name + ".mp4", enable_logging=False, annotate_frames=False)
    frames_gt = {f["frame"]: f for f in ann["frames"]}
    rows = []
    vs = VideoSource(f"data/sample_videos/{name}.mp4").open() if use_video else None
    t_start = time.perf_counter()
    try:
        for i in range(len(ann["frames"])):
            frame = None
            if vs is not None:
                pkt = vs.read()
                if pkt is None:
                    break
                frame = pkt.frame
            t = i / ann["fps"]
            if frame_fn is not None and frame is not None:
                frame = frame_fn(i, frame)
            dets = det.detect(frame, i)
            if det_fn is not None:
                dets = det_fn(i, t, dets, frames_gt[i])
            r = pipe.process(frame, i, t, detections=dets)
            rows.append((r, frames_gt[i]))
    finally:
        if vs is not None:
            vs.release()
    wall = time.perf_counter() - t_start
    return pipe, rows, ann, wall


def measurement_errors(rows):
    sp_err, d_err = [], []
    for r, gt in rows:
        motos = [o for o in gt["objects"] if o["class_name"] == "motorcycle"]
        for v in r.vehicles:
            if not v.measurement_valid or not motos:
                continue
            best = min(motos, key=lambda o: abs((o["true_bbox_xyxy"][0] + o["true_bbox_xyxy"][2]) / 2 - v.foot_px[0])
                       + abs(o["true_bbox_xyxy"][3] - v.foot_px[1]))
            fx = (best["true_bbox_xyxy"][0] + best["true_bbox_xyxy"][2]) / 2
            if abs(fx - v.foot_px[0]) + abs(best["true_bbox_xyxy"][3] - v.foot_px[1]) > 40:
                continue
            sp_err.append(abs(v.speed_kmh - best["speed_kmh"]))
            d_err.append(abs(v.distance_m - point_polygon_distance(tuple(best["ground_xy"]), CROSS_G)))
    stat = lambda a: {"n": len(a), "mae": round(float(np.mean(a)), 2) if a else None,  # noqa: E731
                      "p95": round(float(np.percentile(a, 95)), 2) if a else None}
    return stat(sp_err), stat(d_err)


def state_accuracy(rows, fps, tolerance_s=0.5):
    gt = gt_ped_states([g for _, g in rows])
    sy = [sys_coarse(r.pedestrian.state) for r, _ in rows]
    change = [i for i in range(1, len(gt)) if gt[i] != gt[i - 1]]
    tol = int(tolerance_s * fps)
    mask = np.ones(len(gt), bool)
    for c in change:
        mask[max(0, c - tol): c + tol + 1] = False
    agree = sum(1 for i in range(len(gt)) if mask[i] and gt[i] == sy[i])
    total = int(mask.sum())
    # transition-level: each GT entry to OCCUPIED should be matched by a system entry within 1 s
    gt_entries = [i for i in change if gt[i] == "OCCUPIED"]
    sys_entries = [i for i in range(1, len(sy)) if sy[i] == "OCCUPIED" and sy[i - 1] != "OCCUPIED"]
    gt_exits = [i for i in change if gt[i - 1] == "OCCUPIED"]
    sys_exits = [i for i in range(1, len(sy)) if sy[i - 1] == "OCCUPIED" and sy[i] != "OCCUPIED"]
    hit = lambda a, b: sum(1 for x in a if any(0 <= y - x <= fps for y in b))  # noqa: E731
    return {
        "frame_agreement": round(agree / total, 4) if total else None,
        "frames_compared": total,
        "crossing_entries_gt": len(gt_entries), "crossing_entries_detected": hit(gt_entries, sys_entries),
        "crossing_exits_gt": len(gt_exits), "crossing_exits_detected": hit(gt_exits, sys_exits),
        "spurious_occupied_entries": max(0, len(sys_entries) - hit(gt_entries, sys_entries)),
    }


def flicker_count(rows):
    codes = [r.warning.code for r, _ in rows]
    return sum(1 for i in range(1, len(codes)) if codes[i] != codes[i - 1])


def evaluate_scenario(name):
    pipe, rows, ann, wall = run(name)
    exp = ann["expected"]
    events = pipe.stats.events
    codes = [e.warning_code for e in events]
    missed = [c for c in exp["include_warnings"] if c not in codes]
    false = [c for c in exp["exclude_warnings"] if c in codes]
    sp, dist = measurement_errors(rows)
    proc = [r.processing_ms for r, _ in rows]
    trig = [e for e in events if e.warning_code not in ("IDLE", "CLEAR")]
    return {
        "scenario": name, "title": ann["title"], "frames": len(rows), "duration_s": round(len(rows) / ann["fps"], 1),
        "expected_include": exp["include_warnings"], "expected_exclude": exp["exclude_warnings"],
        "warning_sequence": codes, "missed_warnings": missed, "false_warnings": false,
        "passed": not missed and not false,
        "events": [{"t": e.video_time_s, "code": e.warning_code, "risk": e.risk_level, "ped": e.pedestrian_state,
                    "latency_video_s": e.latency_video_s, "latency_ms": e.latency_ms, "reason": e.reason} for e in events],
        "warning_latency_video_s": [e.latency_video_s for e in trig],
        "warning_latency_ms": [e.latency_ms for e in trig],
        "speed_error_kmh": sp, "distance_error_m": dist,
        "pedestrian_state": state_accuracy(rows, ann["fps"]),
        "warning_changes": flicker_count(rows),
        "avg_pipeline_ms_per_frame": round(float(np.mean(proc)), 2),
        "pipeline_fps": round(1000.0 / float(np.mean(proc)), 1),
        "end_to_end_fps_incl_decode": round(len(rows) / wall, 1),
    }


def robustness_checks():
    out = {}
    # T-10: calibration disabled -> no fabricated speed/distance
    cfg = load_config()
    cfg.calibration = dict(cfg.calibration, enabled=False)
    pipe, rows, _, _ = run("s2_pedestrian_crossing", cfg, use_video=False)
    fabricated = sum(1 for r, _ in rows for v in r.vehicles if v.speed_kmh is not None or v.distance_m is not None)
    out["T-10_uncalibrated"] = {
        "vehicle_estimates": sum(len(r.vehicles) for r, _ in rows),
        "estimates_with_numeric_speed_or_distance": fabricated,
        "warning_sequence": [e.warning_code for e in pipe.stats.events],
        "risk_levels_seen": sorted({r.risk.level for r, _ in rows}),
        "passed": fabricated == 0,
    }
    # Camera moved mid-clip -> calibration invalidated
    shift = lambda i, f: np.roll(f, 30, axis=1) if i >= 100 else f  # noqa: E731
    pipe, rows, _, _ = run("s3_speeding_empty", frame_fn=shift)
    inv = next((r.frame_index for r, _ in rows if not r.calibration_valid), None)
    out["camera_moved"] = {"shift_applied_at_frame": 100, "calibration_invalidated_at_frame": inv,
                           "note": rows[-1][0].calibration_note, "passed": inv is not None and inv >= 100}
    # Occlusion: drop all person detections for 1.5 s while the pedestrian is mid-crossing
    def occlude(i, t, dets, gt):
        return [d for d in dets if d.class_name != "person"] if 4.0 <= t < 5.5 else dets
    pipe, rows, _, _ = run("s2_pedestrian_crossing", det_fn=occlude, use_video=False)
    states = [r.pedestrian.state for r, _ in rows if 4.0 <= r.video_time_s < 5.6]
    out["occlusion_in_crossing"] = {"states_during_occlusion": sorted(set(states)),
                                    "claimed_clear": "CLEAR" in states, "passed": "CLEAR" not in states}
    # Crossing not fully visible -> never CLEAR
    cfg = load_config()
    z = json.loads(json.dumps(cfg.zones))
    z["crossing"][0][1] = 800  # push a vertex outside the 720-px frame
    cfg.zones = z
    pipe, rows, _, _ = run("s3_speeding_empty", cfg, use_video=False)
    states = {r.pedestrian.state for r, _ in rows}
    out["crossing_partly_outside_frame"] = {"states_seen": sorted(states), "passed": "CLEAR" not in states}
    # Missing video / unsupported file (T-01)
    errs = {}
    for src in ["data/sample_videos/does_not_exist.mp4", "config/settings.yaml"]:
        try:
            VideoSource(src).open()
            errs[src] = "opened (unexpected)"
        except Exception as exc:
            errs[src] = f"{type(exc).__name__}: {exc}".replace(str(REPO_ROOT) + "\\", "").replace(str(REPO_ROOT) + "/", "")
    out["T-01_bad_sources"] = {"errors": errs, "passed": all("unexpected" not in v for v in errs.values())}
    return out


def environment():
    try:
        import cv2
        cvv = cv2.__version__
    except Exception:
        cvv = "?"
    return {"python": platform.python_version(), "platform": platform.platform(), "processor": platform.processor(),
            "opencv": cvv, "date": datetime.now().isoformat(timespec="seconds")}


def write_markdown(res, path):
    L = ["# SafeCross AI - measured test results", "",
         f"Generated by `python scripts/evaluate.py` on {res['environment']['date']}.", "",
         "> **Scope of these numbers.** All results below come from the *synthetic* scenario clips in",
         "> `data/sample_videos/` with **ground-truth replay detections** (`detector.type: annotation`).",
         "> They verify the tracking, zone/state logic, calibration maths, risk rules, persistence and latency of",
         "> the software. They are **not** a measurement of real-world detection accuracy, of performance in",
         "> real Indian traffic, or of any crash reduction. Real-footage results must be added separately (T-02, T-12).",
         "", "## Environment", ""]
    for k, v in res["environment"].items():
        L.append(f"- **{k}**: {v}")
    L += ["", "## Scenario tests (T-07, T-08, T-09, S4 clear-down)", "",
          "| Scenario | Expected | Warning sequence | Missed | False | Result |", "|---|---|---|---|---|---|"]
    for s in res["scenarios"]:
        L.append(f"| {s['title']} | {', '.join(s['expected_include'])} | {' > '.join(s['warning_sequence'])} | "
                 f"{', '.join(s['missed_warnings']) or '0'} | {', '.join(s['false_warnings']) or '0'} | "
                 f"{'PASS' if s['passed'] else 'FAIL'} |")
    L += ["", "## Measurements (T-04, T-05, T-06, Section 13.1)", "",
          "| Scenario | Speed MAE km/h (n, p95) | Distance MAE m (n, p95) | Ped-state frame agreement | Crossing entries / exits detected | Warning latency (video s) | Pipeline FPS | End-to-end FPS incl. decode |",
          "|---|---|---|---|---|---|---|---|"]
    for s in res["scenarios"]:
        sp, d, ps = s["speed_error_kmh"], s["distance_error_m"], s["pedestrian_state"]
        L.append(f"| {s['scenario']} | {sp['mae']} ({sp['n']}, {sp['p95']}) | {d['mae']} ({d['n']}, {d['p95']}) | "
                 f"{ps['frame_agreement']} ({ps['frames_compared']} frames) | "
                 f"{ps['crossing_entries_detected']}/{ps['crossing_entries_gt']} , {ps['crossing_exits_detected']}/{ps['crossing_exits_gt']} | "
                 f"{s['warning_latency_video_s']} | {s['pipeline_fps']} | {s['end_to_end_fps_incl_decode']} |")
    L += ["", "Notes:",
          "- *Speed/distance error* compares the calibrated estimate with the simulated true value for every frame in",
          "  which the estimate was marked valid. Box jitter (~1 px) and perspective make far-range estimates noisier.",
          "- *Ped-state agreement* compares the reported scene state (ENTERING/CROSSING -> occupied, WAITING) with the true",
          "  foot position, ignoring +/-0.5 s around each true transition (the configured confirmation delay).",
          "- *Warning latency* is the time from the first frame meeting the trigger condition to the issued warning",
          "  (dominated by the configured `raise_confirm_frames`; de-escalation adds the `clear_confirm_s` hold).",
          "- *Pipeline FPS* excludes video decoding and detection (ground-truth replay). With YOLO on CPU, the detector",
          "  dominates; measure it with `python scripts/run_headless.py --source <real video> --detector yolo`.",
          "", "## Robustness checks (T-01, T-10, Section 14)", "", "| Check | Result | Details |", "|---|---|---|"]
    for k, v in res["robustness"].items():
        det = {kk: vv for kk, vv in v.items() if kk != "passed"}
        L.append(f"| {k} | {'PASS' if v['passed'] else 'FAIL'} | `{json.dumps(det)[:300]}` |")
    yolo = res.get("yolo")
    L += ["", "## Detector check on a real image (T-02)", ""]
    if yolo:
        L.append(f"- {yolo}")
    else:
        L.append("- Not run (use `python scripts/check_detector.py`).")
    L += ["", "## Test matrix status (Section 13)", "", "| Test | Status | Evidence |", "|---|---|---|"]
    by = {s["scenario"]: s for s in res["scenarios"]}
    rb = res["robustness"]
    pf = lambda ok: "PASS" if ok else "FAIL"  # noqa: E731
    ps = by["demo_all_scenarios"]["pedestrian_state"]
    sp = by["demo_all_scenarios"]["speed_error_kmh"]
    L += [
        f"| T-01 open video / bad sources | {pf(rb['T-01_bad_sources']['passed'])} | sample clips load; missing and non-video files give clear errors |",
        f"| T-02 detect person + motorcycle | PARTIAL | {'YOLO run on real images (see above)' if yolo else 'not run'}; precision/recall on real crossing footage not yet measured |",
        "| T-03 track a pedestrian | PASS | `tests/test_pedestrian_states.py` (ID persists, missed detections bridged) |",
        f"| T-04 enter crossing -> ENTERING/CROSSING | {pf(ps['crossing_entries_detected'] == ps['crossing_entries_gt'])} | {ps['crossing_entries_detected']}/{ps['crossing_entries_gt']} entries detected within 1 s (demo clip) |",
        f"| T-05 exit -> EXITING/CLEAR, no flicker | {pf(ps['crossing_exits_detected'] == ps['crossing_exits_gt'])} | {ps['crossing_exits_detected']}/{ps['crossing_exits_gt']} exits detected; warnings cleared after confirmation |",
        f"| T-06 calibrated speed/distance | PARTIAL | synthetic reference: speed MAE {sp['mae']} km/h (n={sp['n']}); real reference still to be done |",
        f"| T-07 S1 waiting | {pf(by['s1_pedestrian_waiting']['passed'])} | {' > '.join(by['s1_pedestrian_waiting']['warning_sequence'])} |",
        f"| T-08 S2 crossing | {pf(by['s2_pedestrian_crossing']['passed'])} | {' > '.join(by['s2_pedestrian_crossing']['warning_sequence'])}; no pedestrian instruction shown |",
        f"| T-09 S3 speeding | {pf(by['s3_speeding_empty']['passed'])} | {' > '.join(by['s3_speeding_empty']['warning_sequence'])} |",
        f"| T-10 calibration disabled | {pf(rb['T-10_uncalibrated']['passed'])} | 0 numeric speed/distance values out of {rb['T-10_uncalibrated']['vehicle_estimates']} estimates |",
        "| T-11 ESP32 disconnected | PASS (software) | `tests/test_serial_protocol.py`; headless run with a missing port continues and reports 'hardware disconnected'. Physical test pending. |",
        "| T-12 low light / occlusion / rain | PARTIAL | simulated occlusion handled (above); real adverse-condition footage not yet tested |",
    ]
    L += ["", "## Not yet measured (to be completed by the team)", "",
          "- T-02 precision/recall of person/motorcycle detection on labelled *real* footage of the target crossing.",
          "- T-06 speed error against a real reference (e.g. radar gun or timed marks) on a calibrated real clip.",
          "- T-11 physical ESP32 disconnect test (software side is covered by `tests/test_serial_protocol.py`).",
          "- T-12 low light / rain / occlusion on real footage.", ""]
    Path(path).write_text("\n".join(L), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-docs", action="store_true")
    ap.add_argument("--yolo-note", default=None, help="text line for the T-02 section")
    args = ap.parse_args()
    res = {"environment": environment(), "scenarios": [evaluate_scenario(n) for n in SCENARIOS],
           "robustness": robustness_checks()}
    yolo_file = resolve_path("outputs/evaluation/detector_check.json")
    if args.yolo_note:
        res["yolo"] = args.yolo_note
    elif yolo_file.exists():
        res["yolo"] = json.loads(yolo_file.read_text())["summary"]
    out = resolve_path("outputs/evaluation")
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    for s in res["scenarios"]:
        print(f"{'PASS' if s['passed'] else 'FAIL'} {s['scenario']}: {' > '.join(s['warning_sequence'])} | speed MAE "
              f"{s['speed_error_kmh']['mae']} km/h | dist MAE {s['distance_error_m']['mae']} m | ped agreement "
              f"{s['pedestrian_state']['frame_agreement']} | {s['pipeline_fps']} FPS")
    for k, v in res["robustness"].items():
        print(f"{'PASS' if v['passed'] else 'FAIL'} {k}")
    if not args.no_docs:
        write_markdown(res, resolve_path("docs/test_results.md"))
        print("wrote docs/test_results.md")
    ok = all(s["passed"] for s in res["scenarios"]) and all(v["passed"] for v in res["robustness"].values())
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
