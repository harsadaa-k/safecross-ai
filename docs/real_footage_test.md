# Real-footage test: Pexels clip 4834901

The first run of SafeCross with **real YOLO detection on real road footage**. Nothing here is
simulated. Run 2026-12-18 on a laptop CPU (Windows 11, YOLOv8n, `device: cpu`).

## The clip

| Field | Value |
|---|---|
| Source | "Footage of a Pedestrian Crossing in the City" by GRace Wu, Pexels video 4834901 (https://www.pexels.com/video/footage-of-a-pedestrian-crossing-in-the-city-4834901/) |
| Licence | Pexels License: free to use, attribution not required (https://www.pexels.com/license/) |
| File | `data/sample_videos/real/pexels_4834901_crossing.mp4`, 1280×720, 29.97 fps, 21.2 s, 8.2 MB (git-ignored, not redistributed) |
| Scene | Elevated view down a city arterial (appears to be Taipei) toward a signalised zebra. Scooters ride away from the camera across the zebra, then queue at the stop line while a group crosses. |
| Not representative of | Indian roads, night, rain, a pole-mounted camera at the target site |

Download it again with:

```powershell
curl.exe -L -o data/sample_videos/real/pexels_4834901_crossing.mp4 https://videos.pexels.com/video-files/4834901/4834901-hd_1280_720_30fps.mp4
```

## Preparation

1. **Camera drift.** The camera is hand-held or on a slowly drifting mount: the view moves up to
   28 px over the clip, about the height of the zebra itself. On the raw clip the camera-motion
   check marked the calibration invalid at 2.5 s ("camera moved ~27px since calibration"), the
   intended safe behaviour. For the detection test the clip was aligned to its first frame with
   `scripts/stabilize_video.py` (ORB features + RANSAC similarity). The remaining drift is
   < 1.2 px, and no frame failed to register.
2. **Zones** (`config/real/pexels_4834901.zones.json`): zebra, the kerbs at both ends of it,
   and the near carriageway as the approach area. Drawn on the first frame.
3. **Calibration** (`config/real/pexels_4834901.calibration.json`), status **approximate**.
   Six points from the lane markings: the dashed lane line is assumed to be the Taiwan standard
   4 m dash plus 6 m gap, and the lane 3.5 m wide. Points not used for the fit agree:
   * the dash ends land 0.13–0.63 m from where a 4 m dash puts them;
   * two parked taxis measure 2.56 m and 2.77 m between wheel contact points (real wheelbases
     are about 2.6–2.75 m);
   * cleanly tracked pedestrians walk at 1.47–1.50 m/s, normal walking speed.

   So the scale is good to roughly 5–10 %. It was not surveyed, so speeds are indicative only.
4. **Reference labels** (`config/real/pexels_4834901.labels.json`), made by eye from one frame
   per second:
   * 0–11 s: nobody on foot on the zebra; scooters ride across it at about 1, 4, 5 and 6 s.
   * 11–14 s: a group waits on the right-hand kerb.
   * 14 s to the end: pedestrians are on the zebra.

   Frames within 0.7 s of a label boundary are not scored.

## What the first run found, and what was changed

YOLOv8n on the full frame (default settings) **never saw the pedestrians on the zebra**. They
are about 20 px tall in the 1280-px frame and about 10 px after YOLO's resize to 640. The
crossing was reported CLEAR or WAITING throughout the crossing phase: a dangerous miss.
Speeds of 60–65 km/h appeared as riders' person boxes and scooter boxes swapped track IDs.

Three general fixes were made (none is specific to this clip) and unit-tested:

| Fix | Where | Setting |
|---|---|---|
| **Crossing zoom:** an extra YOLO pass over an enlarged crop around the crossing and kerbs, merged with class-wise NMS | `safecross/detection/detector.py` | `detector.zoom_crossing` (default off), `zoom_padding`, or explicit `zoom_regions` |
| **Rider filter:** a `person` whose feet are on a detected motorcycle is its rider, not a pedestrian | `safecross/detection/class_filter.py` | `detector.suppress_rider_persons: true` |
| **Fast-person rule:** a `person` on the road outside the crossing and kerbs moving faster than 4 m/s (14.4 km/h) is a rider whose scooter was missed, and is handled as a two-wheeler. On the zebra it stays a rider only while still that fast, so a slow or standing person there always counts as a pedestrian | `safecross/pipeline.py` | `pedestrian_state.max_pedestrian_speed_mps: 4.0` (calibrated mode only) |

### False speeds in the scooter queue

While the scooters queued at the stop line (12–21 s), 171 of 651 speed readings (26 %) were
above 30 km/h, up to 146 km/h, for scooters that were waiting or creeping forward. Frame-by-frame
box histories showed the cause: **tracks jumping between objects**. When a small, distant track
missed its detection for a frame or two, the tracker's fixed 120 px gate (about four scooter
widths) let it take a neighbouring scooter's box, and the 1 s speed fit read the jump as motion.

| Fix | Where | Setting |
|---|---|---|
| **Tracker:** match detections against each track's constant-velocity *predicted* position, with a gate that scales with box size (1.5 × box, 25–120 px) and grows only slightly while coasting; reject matches whose box area differs more than 3× | `safecross/tracking/tracker.py` | `tracker.gate_scale`, `min_gate_px`, `max_size_ratio` |
| **Speed fit uses only continuous history:** it restarts after a detection gap > 0.2 s, a foot point more than 0.5 box sizes from where the track's own motion predicts, or a box-height change > 1.6×. Judged in pixels against box size, because far away one pixel of jitter is several metres | `safecross/vehicle/motion_estimator.py` | `measurement.max_history_gap_s`, `max_step_box_fraction`, `min_step_px`, `max_box_height_ratio` |
| **Physics check:** a speed estimate that changes faster than 8 m/s² (harder than emergency braking) from the track's previous estimate is not shown ("speed changing implausibly fast") | `safecross/vehicle/motion_estimator.py` | `measurement.max_speed_change_mps2` |

| Queue phase, 12–21 s | Before | After |
|---|---|---|
| Speed readings above 30 km/h | 171 of 651 (26 %) | **0 of 418** |
| Highest reading | 146 km/h | **28 km/h** |
| Median / 90th percentile | 17 / 58 km/h | 13 / 19 km/h |
| Free-flowing riders, 0–11 s: tracks with a speed, median, 90th percentile | 20 tracks, 31 km/h, 60 km/h | 22 tracks, 28 km/h, 49 km/h |

The fastest remaining free-flow reading (67 km/h) is a smoothly tracked rider moving about 10 px
per frame with no gaps or swaps, so it is a real measurement, within the calibration's ~5–10 %.
The synthetic evaluation is unchanged (same warning sequences, speed MAE 0.6–2.5 km/h), including
the S2 rider braking at 4 m/s².

## Running it in the dashboard

`config/views/pexels_4834901_crossing_stabilized.yaml` (and one for the raw clip) points the
dashboard at this view's zones and calibration, and turns on YOLO with the crossing zoom. Pick
**pexels 4834901 crossing stabilized** on the Monitor page and press Start. Live mode drops frames
to keep up (about 3–8 FPS processed on CPU), so tracks are shorter than in the offline run below
and some warnings fall back to UNCERTAIN. The raw clip shows the camera-motion check invalidating
the calibration.

## Results

`python scripts/evaluate_real_clip.py --source data/sample_videos/real/pexels_4834901_crossing_stabilized.mp4 --zones config/real/pexels_4834901.zones.json --calibration config/real/pexels_4834901.calibration.json --labels config/real/pexels_4834901.labels.json [--zoom-crossing]`

| Measure (vs hand labels) | Full frame only | With crossing zoom |
|---|---|---|
| Frames with people on the zebra reported CROSSING / ENTERING | **0 %** | **76 %** |
| ...reported CROSSING / ENTERING / UNKNOWN, i.e. never CLEAR | 0 % | **100 %** |
| Empty-zebra frames wrongly reported occupied | 10 % (riders) | **0 %** |
| First occupied report after the labelled start (14.0 s) | never | 14.6 s (+0.6 s) |
| Warning while people are on the zebra | ADVANCE_CAUTION / UNCERTAIN / CLEAR | **CROSSING_OCCUPIED throughout** |
| Processing speed (CPU) | 14–16 FPS (63–71 ms/frame) | **6–7.6 FPS (132–164 ms/frame)** |

Warning sequence with the crossing zoom:

| Time | Clip | SafeCross |
|---|---|---|
| 0.7–11 s | riders pass, zebra empty | SPEED_CAUTION (REDUCE SPEED - CROSSING AHEAD) |
| 11.0 s | group arrives at the kerb (labelled 11 s) | ADVANCE_CAUTION (PEDESTRIAN AHEAD - SLOW DOWN) |
| 14.7 s | group steps onto the zebra (labelled 14 s) | CROSSING_OCCUPIED (PEDESTRIAN CROSSING - SLOW / STOP SAFELY) until the end. Risk CAUTION, not HIGH: the nearest moving rider is at 17 km/h with enough room to stop. Before the queue fix this was HIGH because of a false 60 km/h reading. |

Annotated output: `outputs/pexels_4834901_crossing_stabilized_annotated.mp4` (git-ignored).

## Open problems found on this clip

* **Speed accuracy is still unverified.** The queue no longer produces false high speeds, and
  readings are now physically plausible, but there is no radar or timed reference for this clip.
  **T-06 remains open.** The guards also cost coverage: about 35 % fewer valid speed readings
  in the queue, shown as "measuring" instead.
* **Many pedestrians are still missed.** At 20 s YOLOv8n with zoom finds about 5 of the roughly
  9 people on the zebra. One detection is enough for the crossing state, but recall is low. A
  larger model (e.g. `yolov8s.pt`) or a camera mounted closer to the crossing would help; neither
  was tested.
* **6 FPS with the zoom on CPU** is below real time for 30 fps video (frames are dropped in live
  mode). Use a GPU, or keep the zoom off where pedestrians are larger than about 40 px.
* **Camera mounting.** A real installation must be rigid. This clip shows how quickly a drifting
  view invalidates the zones; the system detects it and stops reporting speed and distance.
* Riders whose scooter is not detected, travelling slower than 4 m/s, still count as pedestrians
  (a conservative error: an extra warning, never a missed one).
* Daytime, dry, one site only. T-12 (night, rain, glare) is untested.
