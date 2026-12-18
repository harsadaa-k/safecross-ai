"""T-02 helper: run the configured YOLO detector on real images and report detections.

    python scripts/check_detector.py                       # Ultralytics sample images (bus.jpg, zidane.jpg)
    python scripts/check_detector.py --images a.jpg b.jpg  # your own labelled test frames
    python scripts/check_detector.py --video clip.mp4 --every 10

Writes annotated copies to outputs/evaluation/detector_check/ and a JSON summary.
For precision/recall, label a sample of frames and compare counts manually or with
your annotation tool - this script reports raw detections only.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from safecross.config import load_config, resolve_path  # noqa: E402
from safecross.detection.detector import YoloDetector  # noqa: E402
from safecross.video.source import VideoSource  # noqa: E402


def frames_from(args):
    if args.video:
        with VideoSource(args.video) as vs:
            while True:
                pkt = vs.read()
                if pkt is None:
                    return
                if pkt.frame_index % args.every == 0:
                    yield f"{Path(args.video).stem}_f{pkt.frame_index}", pkt.frame
        return
    paths = args.images
    if not paths:
        from ultralytics.utils import ASSETS
        paths = [str(ASSETS / "bus.jpg"), str(ASSETS / "zidane.jpg")]
    for p in paths:
        img = cv2.imread(str(p))
        if img is None:
            print(f"could not read {p}")
            continue
        yield Path(p).stem, img


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--images", nargs="*")
    ap.add_argument("--video")
    ap.add_argument("--every", type=int, default=10)
    args = ap.parse_args()
    cfg = load_config().settings["detector"]
    det = YoloDetector(cfg.get("model", "models/yolov8n.pt"), cfg.get("confidence", 0.35), cfg.get("iou", 0.5),
                       cfg.get("image_size", 640), cfg.get("device", "cpu"), cfg.get("class_map"))
    out = resolve_path("outputs/evaluation/detector_check")
    out.mkdir(parents=True, exist_ok=True)
    rows, times = [], []
    for name, img in frames_from(args):
        t0 = time.perf_counter()
        dets = det.detect(img, 0)
        times.append((time.perf_counter() - t0) * 1000)
        for d in dets:
            x1, y1, x2, y2 = map(int, d.bbox_xyxy)
            col = (255, 170, 40) if d.class_name == "person" else (40, 200, 255)
            cv2.rectangle(img, (x1, y1), (x2, y2), col, 2)
            cv2.putText(img, f"{d.class_name} {d.confidence:.2f}", (x1, max(12, y1 - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                        col, 1, cv2.LINE_AA)
        cv2.imwrite(str(out / f"{name}.jpg"), img)
        counts = {c: sum(1 for d in dets if d.class_name == c) for c in ("person", "motorcycle")}
        rows.append({"image": name, "counts": counts, "confidences": [round(d.confidence, 2) for d in dets]})
        print(f"{name}: {counts} conf={[round(d.confidence, 2) for d in dets]} ({times[-1]:.0f} ms)")
    # first inference includes warm-up; report the rest when available
    steady = times[1:] if len(times) > 1 else times
    summary = (f"{det.describe()}: {len(rows)} real image(s) "
               f"({', '.join(r['image'] + ' ' + str(r['counts']) for r in rows)}); "
               f"mean inference {sum(steady) / max(1, len(steady)):.0f} ms/frame on this machine (after warm-up). "
               "Raw detections only - precision/recall on labelled crossing footage still to be measured.")
    (out.parent / "detector_check.json").write_text(json.dumps({"summary": summary, "rows": rows}, indent=2))
    print(summary)


if __name__ == "__main__":
    main()
