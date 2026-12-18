"""Generate the synthetic scenario clips, their ground-truth annotations and the
example zone/calibration configuration matching the synthetic camera.

    python scripts/generate_sample_videos.py            # all clips
    python scripts/generate_sample_videos.py --only s2_pedestrian_crossing

Outputs:
    data/sample_videos/<scenario>.mp4
    data/annotations/<scenario>.json
    config/crossing_zones.example.json, config/calibration.example.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from safecross.config import resolve_path, save_json  # noqa: E402
from safecross.simulation import scene  # noqa: E402
from safecross.simulation.scenarios import annotation_header, build_all, render_scenario  # noqa: E402


def write_clip(sc, out_dir: Path, ann_dir: Path) -> Path:
    out = out_dir / f"{sc.name}.mp4"
    writer = cv2.VideoWriter(str(out), cv2.VideoWriter_fourcc(*"mp4v"), scene.FPS, (scene.FRAME_W, scene.FRAME_H))
    if not writer.isOpened():
        raise RuntimeError("OpenCV could not open an mp4v VideoWriter")
    frames = []
    for img, ann in render_scenario(sc):
        writer.write(img)
        frames.append(ann)
    writer.release()
    data = annotation_header(sc)
    data["frames"] = frames
    with open(ann_dir / f"{sc.name}.json", "w", encoding="utf-8") as fh:
        json.dump(data, fh, separators=(",", ":"))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", help="generate a single scenario by name")
    args = ap.parse_args()
    out_dir = resolve_path("data/sample_videos")
    ann_dir = resolve_path("data/annotations")
    out_dir.mkdir(parents=True, exist_ok=True)
    ann_dir.mkdir(parents=True, exist_ok=True)
    save_json("config/crossing_zones.example.json", scene.zones_config())
    save_json("config/calibration.example.json", scene.calibration_config())
    for sc in build_all():
        if args.only and sc.name != args.only:
            continue
        path = write_clip(sc, out_dir, ann_dir)
        print(f"wrote {path.relative_to(resolve_path('.'))} ({sc.duration_s:.0f}s) - {sc.title}")


if __name__ == "__main__":
    main()
