# SafeCross AI

**AI-powered adaptive pedestrian-crossing and two-wheeler safety prototype.**
Road Safety Innovation Challenge & Hackathon 2027 · Theme: *Protecting Two-Wheeler Riders and Pedestrians*

> SafeCross AI is a software-first, camera-based pedestrian-crossing safety prototype that detects
> pedestrians and two-wheelers, estimates approach and stopping risk when calibrated data is
> available, and issues context-aware warnings through a dashboard and an on-screen virtual rider sign.
>
> **Scope: software-only prototype.** No hardware is needed to run or demo it. A physical roadside
> display (ESP32 sign) is kept as documented future work.

⚠️ **Safety boundary.** This is an experimental warning aid. It is not a certified traffic signal,
does not guarantee collision prevention, and must not be connected to public-road signals or
deployed on a live road without approvals and safety engineering.

---

## 1. Theme and problem

At some pedestrian crossings, two-wheeler riders approach at a speed or distance that makes it hard
to stop safely when a pedestrian is waiting or already crossing. Pedestrians and riders may notice
each other too late, and fixed signs cannot say what is happening at the crossing right now.

## 2. Solution and intended users

A fixed camera watches one crossing. SafeCross:

1. detects **pedestrians and motorcycles** (YOLOv8n) and tracks them with temporary IDs,
2. classifies the pedestrian situation: **WAITING / ENTERING / CROSSING / EXITING / CLEAR / UNKNOWN**,
3. estimates each rider's **speed, distance to the crossing and stopping margin**, only when the
   camera is calibrated,
4. picks a **context-specific rider warning**, with persistence so it does not flicker:

| Scenario | Situation | Warning (priority) |
|---|---|---|
| S1 | Pedestrian waiting + rider approaching with elevated risk | `ADVANCE_CAUTION`: PEDESTRIAN AHEAD - SLOW DOWN (Medium) |
| S2 | Pedestrian in the crossing + rider approaching | `CROSSING_OCCUPIED`: PEDESTRIAN CROSSING - SLOW / STOP SAFELY (High, alert tone) |
| S3 | Crossing empty + rider above the speed criterion | `SPEED_CAUTION`: REDUCE SPEED - CROSSING AHEAD (Medium) |
| S4 | Event over, clear state confirmed | `CLEAR`: CROSSING CLEAR, then `IDLE`: CROSSING MONITORING |
| - | Detection, tracking or calibration unreliable | `UNCERTAIN`: CAUTION - CHECK ROAD AHEAD |

5. explains every decision on a **Streamlit dashboard** and in an **event log**, and shows the
   rider-facing warning on an on-screen **virtual rider sign**: short sign text, red / amber / blue
   lamps (deliberately no green) and an alert tone for `CROSSING_OCCUPIED`.

**Users:** pedestrians and two-wheeler riders (protected), a road-safety authority, campus or
pilot operator (runs it), and the project team and evaluators (prototype, using sample or
controlled footage).

## 3. How it works

```
VIDEO (file / USB camera) -> Detector (person + motorcycle) -> Tracker (temporary IDs)
  -> Pedestrian state engine (zones + temporal confirmation)
  -> Vehicle motion engine (homography -> speed, distance, closing speed, validity)
  -> Risk engine (d_stop = v*t_r + v^2/(2*a_eff); margin = distance - d_stop - buffer - uncertainty)
  -> Warning state manager (escalate after N frames, clear after confirmation + minimum hold)
  -> Dashboard + virtual rider sign + JSONL/CSV event log
```

* **Calibration.** At least 4 measured road points define a homography from image to ground plane.
  Without it, no km/h or metres are ever shown, speed warnings are disabled, and approach is judged
  in pixels only.
* **Safety rules in code.** There is never a "safe to cross" message and never an instruction to
  pedestrians (both checked by tests). A track lost inside the crossing gives UNKNOWN, not CLEAR. A
  crossing polygon outside the frame never gives CLEAR. A camera move invalidates the calibration.
* **Transparency.** Every frame carries a reason, for example *"Pedestrian in crossing + approaching
  vehicle + insufficient estimated stopping margin (vehicle #6 45 km/h, 38.2 m to crossing, est.
  stopping distance 36.7 m, margin -5.3 m)"* (taken from a demo-run event log).

Details: [docs/architecture.md](docs/architecture.md) · requirement-by-requirement mapping:
[docs/requirements_traceability.md](docs/requirements_traceability.md)

**Future work: physical roadside sign.** The virtual sign shows exactly what a roadside display
would show. A tabletop ESP32 version (OLED + LEDs + buzzer, fed one JSON line per warning change)
is already designed in [firmware/esp32_safecross/](firmware/esp32_safecross/README.md) and
`safecross/hardware/`, but it was not built for this submission and is off by default.

## 4. Setup and run

Tested with **Python 3.11.9 on Windows 11, CPU only**.

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

The YOLO weights (`models/yolov8n.pt`, 6.5 MB) download automatically on the first YOLO run. See
[models/README.md](models/README.md) for the manual download and checksum.

The synthetic demo clips are included. Regenerate them, and the example zone and calibration
files, with:

```powershell
python scripts/generate_sample_videos.py
```

### Dashboard

```powershell
streamlit run app/main.py
```

Open http://localhost:8501. The **Monitor** page opens first: pick **demo all scenarios** in the
sidebar and press **Start**. You will see the warning banner on top, the annotated video, and on the
right the virtual rider sign plus three cards (crossing state, risk, nearest rider). The banner goes SPEED_CAUTION → CLEAR → IDLE →
ADVANCE_CAUTION → … → CROSSING_OCCUPIED (HIGH) → CLEAR → IDLE.

Pages:
* **Monitor**: choose a video and press Start. Upload, camera, calibration on/off and the sign's
  alert tone are under **Options**.
* **Events**: the warning log of each run, with CSV download.
* **Setup**: crossing zones and calibration for your camera view (saved to git-ignored files).
  Risk thresholds and detector settings are edited in `config/risk_parameters.yaml` and
  `config/settings.yaml`.

### Command line

```powershell
python scripts/run_headless.py --source data/sample_videos/s2_pedestrian_crossing.mp4 --save-video
python scripts/run_headless.py --source my_crossing.mp4 --detector yolo --show
python scripts/run_headless.py --source 0 --max-frames 600          # USB camera
python scripts/run_headless.py --no-calibration                     # T-10 behaviour
python -m pytest                                                    # 59 unit/integration tests
python scripts/evaluate.py                                          # test matrix -> docs/test_results.md
python scripts/check_detector.py --images frame1.jpg frame2.jpg     # T-02 on your own frames
```

### Configuration

| File | What |
|---|---|
| `config/settings.yaml` | video source, detector (model, confidence, class map), tracker, camera-motion check, logging (plus the off-by-default future-work `hardware` block) |
| `config/risk_parameters.yaml` | reaction time, deceleration, road factor, buffer, thresholds, persistence. All are **configurable assumptions, not certified limits.** |
| `config/crossing_zones.example.json` | crossing / waiting / approach polygons. Your own version goes in `config/crossing_zones.json`. |
| `config/calibration.example.json` | homography reference points. Your own version goes in `config/calibration.json`. |
| `config/views/<video name>.yaml` | optional **camera-view profile**: zones file, calibration file and detector overrides for one video. Picked up automatically by the dashboard and `run_headless.py` when that video is selected. |

To use a **real crossing**: record a fixed-camera clip with permission, then draw zones and
calibrate on the *Setup* page ([docs/calibration_guide.md](docs/calibration_guide.md)). Then run it
with detector `auto` or `yolo`. If you test several camera views, give each video a profile, as
`config/views/pexels_4834901_crossing_stabilized.yaml` does for the real test clip; the Setup page
then edits that view's own files.

## 5. Data sources, model and cost

* **Video:** the included clips are **synthetic**, rendered by `scripts/generate_sample_videos.py`
  from a known geometry, with ground-truth boxes, positions and speeds. They contain no real
  people. The pretrained YOLO does not detect the drawn figures, so these clips are run with
  ground-truth replay and are labelled **SIMULATION** everywhere. Real footage rules and
  suggested sources are in [data/README.md](data/README.md).
* **Model:** YOLOv8n (COCO, Ultralytics, AGPL-3.0). See [models/README.md](models/README.md).
* **Cost:** ₹0 extra. It runs on a laptop CPU with free software. A future tabletop sign would cost
  about ₹750-1,300 ([docs/parts_and_costs.md](docs/parts_and_costs.md)).

## 6. Results

Full report: [docs/test_results.md](docs/test_results.md), regenerated by `python scripts/evaluate.py`.

**Conditions:** synthetic clips (1280×720 @ 20 fps, simulated ~1 px box jitter, 4 % missed
detections), calibrated synthetic camera, ground-truth replay detections, laptop CPU (Intel,
Windows 11).

| Test | Result |
|---|---|
| T-07 S1 waiting | PASS: ADVANCE_CAUTION → CLEAR → IDLE |
| T-08 S2 crossing | PASS: ADVANCE_CAUTION → CROSSING_OCCUPIED (HIGH) → CLEAR → IDLE; no pedestrian instruction |
| T-09 S3 speeding | PASS: SPEED_CAUTION → CLEAR → IDLE; a 22 km/h rider gives no warning |
| T-04 / T-05 entry and exit | 2/2 crossing entries and 2/2 exits detected within 1 s; ped-state frame agreement 0.99-1.0 |
| T-06 speed / distance vs truth | speed MAE 0.6-2.5 km/h (p95 ≤ 7.2 km/h), distance MAE 0.13-0.23 m |
| Warning latency | 0.1 s (3-frame confirmation) to raise; clearing waits the configured 1.5 s confirmation |
| T-10 uncalibrated | PASS: 0 numeric speed/distance values out of 303 estimates |
| Camera moved / occlusion / crossing partly out of frame | PASS: calibration invalidated 35 frames after a 30 px shift; never claimed CLEAR |
| T-01 bad sources | PASS |
| T-11 ESP32 disconnect | N/A: hardware deferred (future work) |
| Performance | logic pipeline ≈ 125-300 FPS (no detector); **full YOLOv8n pipeline ≈ 13.6 FPS (73 ms/frame) on CPU** |
| T-02 detector on real images | YOLOv8n found 3/3 and 2/2 people in two Ultralytics sample photos |

**Real footage** ([docs/real_footage_test.md](docs/real_footage_test.md)): Pexels clip 4834901,
a real city crossing with scooters and a crowd crossing, real YOLOv8n detection, approximate
calibration from lane markings, scored against hand labels.

| Measure | Result |
|---|---|
| People on the zebra, crossing reported occupied or UNKNOWN (never CLEAR) | **100 %** of frames with the crossing zoom on (0 % without it) |
| Empty zebra wrongly reported occupied | 0 % |
| Warning sequence | SPEED_CAUTION → ADVANCE_CAUTION when the group reached the kerb (11 s) → CROSSING_OCCUPIED 0.6 s after they stepped on (14.7 s) |
| Speed in the scooter queue | false readings above 30 km/h: 171 of 651 → **0** (max 146 → 28 km/h) after the tracker and speed-consistency fixes. Accuracy against a reference is **not verified** (T-06). |
| Processing speed | 6–7.6 FPS on CPU with the crossing zoom, 14–16 FPS without |

**Known limitations and failure cases**
* The S1-S3 numbers come from simulation. On real footage, one daytime clip from one site has
  been tested (above). Real speed error (T-06 against a radar or timed reference) and adverse
  conditions (T-12: night, rain, glare) are **not yet measured**.
* Where pedestrians on the zebra are small (under about 40 px tall), YOLOv8n misses them on the
  full frame. Turn on `detector.zoom_crossing`, which costs about 2.5× processing time on CPU.
* Stopping-margin estimates assume constant speed. A rider who is already braking is still
  warned until their speed drops (conservative).
* Riders are also detected as `person`. A person on a detected motorcycle, or moving faster than
  4 m/s on the road, is treated as a rider. A slow rider whose scooter is missed, or a rider
  stopped on the crossing, still counts as a pedestrian (an extra warning, never a missed one).
* In dense traffic, tracks can still swap between neighbouring boxes. Speed is then shown as
  "measuring" until the track has 0.4 s of consistent history again, rather than as a number.
* Speed and distance error grows with distance and is invalid on a sloped road. Moving the
  camera requires recalibration.
* About 14 FPS on CPU is enough for the demo. Use a GPU (`detector.device: cuda:0`) or a
  lower `process_width` for real time at higher resolutions.

## 7. Demo video and pitch deck

* Demo video (≤ 2 min): `<Google Drive link, viewable by anyone with the link>`. Script:
  [docs/demo_script.md](docs/demo_script.md)
* Pitch deck (10 slides): [submission/SafeCross_AI_Pitch_Deck.pdf](submission/SafeCross_AI_Pitch_Deck.pdf).
  Idea submission (9 slides): [submission/SafeCross_AI_Idea_Submission.pdf](submission/SafeCross_AI_Idea_Submission.pdf).
  Both are generated by `python submission/build/make_decks.py`.

## 8. Team

**Code Clashers**

* Harsada K
* Srijith S

## Repository layout

```
app/                 Streamlit dashboard (main.py + pages/ + components/)
safecross/           pipeline.py and one package per module (video, detection, tracking, geometry,
                     pedestrian, vehicle, risk, warnings, logging, visualization, simulation;
                     hardware/ = future-work sign adapter, off by default)
config/              settings, risk parameters, example zones and calibration
firmware/            future work: ESP32 sign sketch, wiring diagram, build notes (not built)
scripts/             sample-video generator, headless runner, evaluation, detector check, diagram
tests/               pytest suite (rules, stopping distance, pedestrian states, serial protocol, pipeline)
data/                synthetic sample videos + annotations, data README
models/              model README (weights downloaded, not committed)
docs/                architecture, calibration guide, demo script, parts and costs, test results,
                     traceability, submission guide
outputs/             generated logs and videos (git-ignored)
```
