# Calibration guide (Section 12.2)

SafeCross reports km/h and metres **only** when a valid calibration exists. Without one, the
dashboard shows *UNCALIBRATED*, the vehicle table shows `n/a`, speed-based warnings (S3) are
disabled, and approach is judged in pixels only (test T-10).

## 1. Fix the camera

Mount the camera rigidly, high and looking along the approach lane toward the crossing. The
entire crossing polygon must be inside the frame. Do not move or zoom after calibrating. The
built-in camera-motion check invalidates the calibration if the image shifts by more than
`camera_motion.max_shift_px` (default 8 px).

## 2. Choose and measure reference points (at least 4, more is better)

Pick points **on the road surface**, spread over the area where you need measurements:

* the two kerb corners of the near edge of the crossing,
* the two kerb corners of the far edge of the crossing,
* one or two points 20-40 m upstream along the kerb (e.g. lamp-post bases, road-marking ends).

Set up a ground coordinate system in metres:

* **X**: across the road (0 at the left kerb as seen from the camera),
* **Y**: along the road (0 at the near edge of the crossing or at a kerb line, increasing upstream).

Measure each point with a measuring tape or wheel. Lane and marking dimensions from drawings can
give *approximate* values. If you use them, set `status: approximate`.

## 3. Find the pixel positions

Open **Settings → Calibration** in the dashboard, choose the reference video and read the pixel
coordinates of each point from the preview (or from any image viewer on a frame of the same
camera). The frame size must match the processed frame. Calibration and zones are rescaled
automatically when `frame_size` differs.

## 4. Enter, validate, save

Enter `image_x, image_y, ground_X_m, ground_Y_m` per point. The page shows:

* the **mean reprojection error** in metres. With more than 4 points it shows how consistent your
  measurements are. Aim for less than 0.3 m.
* a **projected ground grid** (5 m lines along the road, 1 m across). Its lines must follow the
  kerbs and lane markings. If they do not, a point is wrong.

Save to write `config/calibration.json` (git-ignored). The file format is:

```json
{
  "enabled": true,
  "method": "homography",
  "status": "measured",
  "frame_size": [1920, 1080],
  "image_points": [[x, y], ...],
  "ground_points": [[X, Y], ...],
  "notes": "Measured with 30 m tape on 2027-01-10; camera on 6 m pole"
}
```

## 5. Check against a reference (T-06)

Ride or drive through at a known speed, for example by GPS speedometer or by timing between two
marks a known distance apart. Compare it with the dashboard estimate and record the errors in
`docs/test_results.md`. Expect larger errors far from the camera and outside the area covered by
your reference points.

## 6. Draw the zones

In **Settings → Crossing zones**, adjust the crossing polygon, the waiting areas (kerb space where
people wait, about 1-2.5 m deep) and the approach area (the lane upstream that you want to
monitor). Use foot positions, because zones are tested against the bottom-centre of each
detection box.

## Limitations

* A homography assumes a flat road. Slopes and camber add error.
* Box bottoms are only approximations of ground contact. Occlusion and motion blur add error.
* Errors grow with distance because one pixel covers more metres far away.
* Moving the camera invalidates everything. Recalibrate, then press *Save*. A new run resets the
  camera-motion reference.
