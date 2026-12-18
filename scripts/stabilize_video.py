"""Align every frame of a hand-held / drifting clip to its first frame.

SafeCross assumes a fixed camera (zones and calibration are drawn once). Stock footage is
often slightly hand-held, so for offline testing we register each frame to frame 0 with ORB
features + a RANSAC similarity transform and write a stabilised copy. Moving road users are
rejected as RANSAC outliers because the static background dominates.

    python scripts/stabilize_video.py data/sample_videos/real/clip.mp4 [out.mp4]

This is a test-preparation tool, not part of the live pipeline: on a real installation the
camera must be mounted rigidly, and the camera-motion check invalidates calibration if it moves.
"""
import argparse
import sys
from pathlib import Path

import cv2
import numpy as np


def stabilize(src: Path, dst: Path) -> dict:
    cap = cv2.VideoCapture(str(src))
    if not cap.isOpened():
        raise SystemExit(f"cannot open {src}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    ok, ref = cap.read()
    if not ok:
        raise SystemExit("empty video")
    h, w = ref.shape[:2]
    orb = cv2.ORB_create(3000)
    ref_kp, ref_des = orb.detectAndCompute(cv2.cvtColor(ref, cv2.COLOR_BGR2GRAY), None)
    matcher = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
    out = cv2.VideoWriter(str(dst), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    out.write(ref)
    last = np.eye(2, 3, dtype=np.float64)
    shifts, fails, n = [], 0, 1
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        kp, des = orb.detectAndCompute(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), None)
        m = None
        if des is not None:
            matches = sorted(matcher.match(des, ref_des), key=lambda x: x.distance)[:800]
            if len(matches) >= 20:
                a = np.float32([kp[x.queryIdx].pt for x in matches])
                b = np.float32([ref_kp[x.trainIdx].pt for x in matches])
                m, inl = cv2.estimateAffinePartial2D(a, b, method=cv2.RANSAC, ransacReprojThreshold=2.0)
                if m is None or inl.sum() < 30:
                    m = None
        if m is None:
            fails += 1
            m = last
        last = m
        shifts.append(float(np.hypot(m[0, 2], m[1, 2])))
        out.write(cv2.warpAffine(frame, m, (w, h), borderMode=cv2.BORDER_REPLICATE))
        n += 1
    out.release()
    cap.release()
    return {"frames": n, "max_shift_px": round(max(shifts or [0]), 1), "registration_failures": fails}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("source")
    ap.add_argument("output", nargs="?")
    a = ap.parse_args()
    src = Path(a.source)
    dst = Path(a.output) if a.output else src.with_name(src.stem + "_stabilized.mp4")
    print(stabilize(src, dst), "->", dst)
    return 0


if __name__ == "__main__":
    sys.exit(main())
