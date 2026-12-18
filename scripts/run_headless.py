"""Process a video without the dashboard: events log, metrics and (optionally) an annotated video.

    python scripts/run_headless.py                                   # source from config/settings.yaml
    python scripts/run_headless.py --source data/sample_videos/s2_pedestrian_crossing.mp4 --save-video
    python scripts/run_headless.py --source my_crossing.mp4 --detector yolo
    python scripts/run_headless.py --source 0 --max-frames 600       # USB camera
    python scripts/run_headless.py --no-calibration                  # T-10 behaviour
    python scripts/run_headless.py --serial-port COM5                # mirror warnings to the ESP32
    python scripts/run_headless.py --source clip.mp4 --zones clip.zones.json --calibration clip.calibration.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from safecross.config import apply_view_profile, load_config, resolve_path  # noqa: E402
from safecross.pipeline import run_video  # noqa: E402
from safecross.video.source import VideoSourceError  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", help="video file or camera index (default: settings.yaml)")
    ap.add_argument("--detector", choices=["auto", "yolo", "annotation"])
    ap.add_argument("--max-frames", type=int)
    ap.add_argument("--save-video", action="store_true", help="write outputs/<name>_annotated.mp4")
    ap.add_argument("--show", action="store_true", help="show an OpenCV window (press q to stop)")
    ap.add_argument("--no-calibration", action="store_true")
    ap.add_argument("--serial-port", help="enable hardware output on this port")
    ap.add_argument("--zones", help="crossing-zones JSON for this camera view (default: settings.yaml)")
    ap.add_argument("--calibration", help="calibration JSON for this camera view (default: settings.yaml)")
    ap.add_argument("--zoom-crossing", action="store_true",
                    help="extra detection pass on an enlarged crop around the crossing (small, distant pedestrians)")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    cfg = load_config(zones_path=args.zones, calibration_path=args.calibration)
    source = args.source if args.source is not None else cfg.video_source
    if isinstance(source, str) and source.isdigit():
        source = int(source)
    if not (args.zones or args.calibration):
        prof = apply_view_profile(cfg, source)
        if prof and not args.quiet:
            print(f"camera-view profile: {prof.name}")
    if args.detector:
        cfg.settings["detector"]["type"] = args.detector
    if args.zoom_crossing:
        cfg.settings["detector"]["zoom_crossing"] = True
    if args.no_calibration:
        cfg.calibration = dict(cfg.calibration, enabled=False)
    if args.serial_port:
        cfg.settings["hardware"].update(enabled=True, port=args.serial_port)

    writer = {"w": None}
    out_path = resolve_path("outputs") / f"{Path(str(source)).stem}_annotated.mp4"

    def on_result(r):
        if not args.quiet and r.warning.changed:
            e = r.warning.event
            print(f"[{r.video_time_s:7.2f}s] {e.previous_code} -> {e.warning_code} ({e.risk_level}, ped {e.pedestrian_state}) "
                  f"latency {e.latency_video_s}s | {e.reason}")
        img = r.annotated_frame
        if args.save_video and img is not None:
            if writer["w"] is None:
                h, w = img.shape[:2]
                writer["w"] = cv2.VideoWriter(str(out_path), cv2.VideoWriter_fourcc(*"mp4v"), 20, (w, h))
            writer["w"].write(img)
        if args.show and img is not None:
            cv2.imshow("SafeCross AI", img)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                return False
        return True

    try:
        pipe, summary = run_video(source, cfg, args.max_frames, on_result, realtime=args.show,
                                  annotate_frames=args.save_video or args.show)
    except VideoSourceError as exc:
        print(f"ERROR: {exc}")
        sys.exit(2)
    finally:
        if writer["w"] is not None:
            writer["w"].release()
        if args.show:
            cv2.destroyAllWindows()
    if args.save_video:
        summary["annotated_video"] = str(out_path)
    summary["hardware"] = pipe.serial.status + (f" ({pipe.serial.last_error})" if pipe.serial.last_error else "")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
