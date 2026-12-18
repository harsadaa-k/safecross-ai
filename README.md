# SafeCross AI

**AI-powered adaptive pedestrian-crossing and two-wheeler safety prototype.**
Road Safety Innovation Challenge & Hackathon 2027 · Theme: *Protecting Two-Wheeler Riders and Pedestrians*

> SafeCross AI is a software-first, camera-based pedestrian-crossing safety prototype that detects
> pedestrians and two-wheelers, estimates approach and stopping risk when calibrated data is
> available, and issues context-aware warnings through a dashboard and optional ESP32-controlled display.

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
| S2 | Pedestrian in the crossing + rider approaching | `CROSSING_OCCUPIED`: PEDESTRIAN CROSSING - SLOW / STOP SAFELY (High, buzzer) |
| S3 | Crossing empty + rider above the speed criterion | `SPEED_CAUTION`: REDUCE SPEED - CROSSING AHEAD (Medium) |
| S4 | Event over, clear state confirmed | `CLEAR`: CROSSING CLEAR, then `IDLE`: CROSSING MONITORING |
| - | Detection, tracking or calibration unreliable | `UNCERTAIN`: CAUTION - CHECK ROAD AHEAD |

5. explains every decision on a **Streamlit dashboard** and in an **event log**, and can mirror the
   warning to an **ESP32 OLED/LED/buzzer** unit.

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
  -> Dashboard + JSONL/CSV event log -> optional ESP32 (JSON line per change + 2 s heartbeat)
```

* **Calibration.** At least 4 measured road points define a homography from image to ground plane.
  Without it, no km/h or metres are ever shown, speed warnings are disabled, and approach is judged
  in pixels only.
* **Safety rules in code.** There is never a "safe to cross" message and never an instruction to
  pedestrians (both checked by tests). A track lost inside the crossing gives UNKNOWN, not CLEAR. A
  crossing polygon outside the frame never gives CLEAR. A camera move invalidates the calibration.
  The ESP32 falls back to *SYSTEM NOT CONNECTED* after 5 s without data.
* **Transparency.** Every frame carries a reason, for example *"Pedestrian in crossing + approaching
  vehicle + insufficient estimated stopping margin (vehicle #6 45 km/h, 38.2 m to crossing, est.
  stopping distance 36.7 m, margin -5.3 m)"* (taken from a demo-run event log).

Details: [docs/architecture.md](docs/architecture.md) · requirement-by-requirement mapping:
[docs/requirements_traceability.md](docs/requirements_traceability.md)

**Hardware circuit (optional):** ESP32 + SSD1306 OLED (I2C 21/22), buzzer via NPN on GPIO25, and
red/amber/blue LEDs on GPIO26/27/14. There is deliberately no green LED. See
[firmware/esp32_safecross/README.md](firmware/esp32_safecross/README.md).

![wiring](firmware/esp32_safecross/wiring_diagram.png)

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

Open http://localhost:8501 → **Live Monitor** → choose `data/sample_videos/demo_all_scenarios.mp4`
→ **Start**. Expected output: the annotated video with zones, boxes, track IDs and per-rider
speed/distance/margin; the crossing-status, risk and system cards; the coloured warning banner
going SPEED_CAUTION → CLEAR → IDLE → ADVANCE_CAUTION → … → CROSSING_OCCUPIED (HIGH) → CLEAR → IDLE;
and the event history.

Pages:
* **Live Monitor**: source (sample, uploaded file or camera index), detector, calibration on/off,
  ESP32 port, start/stop.
* **Events & results**: event logs with filters, latency, CSV export, and the measured test results.
* **Settings**: crossing zones (editable polygons with preview), calibration (points table,
  reprojection error, projected ground grid), risk parameters, video/detector/serial settings.
  These save to git-ignored override files.

### Command line

```powershell
python scripts/run_headless.py --source data/sample_videos/s2_pedestrian_crossing.mp4 --save-video
python scripts/run_headless.py --source my_crossing.mp4 --detector yolo --show
python scripts/run_headless.py --source 0 --max-frames 600          # USB camera
python scripts/run_headless.py --no-calibration                     # T-10 behaviour
python scripts/run_headless.py --serial-port COM5                   # mirror to ESP32
python -m pytest                                                    # 59 unit/integration tests
python scripts/evaluate.py                                          # test matrix -> docs/test_results.md
python scripts/check_detector.py --images frame1.jpg frame2.jpg     # T-02 on your own frames
```

### Configuration

| File | What |
|---|---|
| `config/settings.yaml` | video source, detector (model, confidence, class map), tracker, camera-motion check, serial port, logging |
| `config/risk_parameters.yaml` | reaction time, deceleration, road factor, buffer, thresholds, persistence. All are **configurable assumptions, not certified limits.** |
| `config/crossing_zones.example.json` | crossing / waiting / approach polygons. Your own version goes in `config/crossing_zones.json`. |
| `config/calibration.example.json` | homography reference points. Your own version goes in `config/calibration.json`. |

To use a **real crossing**: record a fixed-camera clip with permission, then draw zones and
calibrate in *Settings* ([docs/calibration_guide.md](docs/calibration_guide.md)). Then run it
with detector `auto` or `yolo`.

## 5. Data sources, hardware components and cost

* **Video:** the included clips are **synthetic**, rendered by `scripts/generate_sample_videos.py`
  from a known geometry, with ground-truth boxes, positions and speeds. They contain no real
  people. The pretrained YOLO does not detect the drawn figures, so these clips are run with
  ground-truth replay and are labelled **SIMULATION** everywhere. Real footage rules and
  suggested sources are in [data/README.md](data/README.md).
* **Model:** YOLOv8n (COCO, Ultralytics, AGPL-3.0). See [models/README.md](models/README.md).
* **Hardware (optional):** about ₹750-1,300 for the ESP32, OLED, buzzer and LEDs. See
  [docs/parts_and_costs.md](docs/parts_and_costs.md).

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
| T-01 bad sources, T-11 serial disconnect (software) | PASS |
| Performance | logic pipeline ≈ 125-300 FPS (no detector); **full YOLOv8n pipeline ≈ 13.6 FPS (73 ms/frame) on CPU** |
| T-02 detector on real images | YOLOv8n found 3/3 and 2/2 people in two Ultralytics sample photos. **Motorcycle recall and precision on real crossing footage: not yet measured.** |

**Known limitations and failure cases**
* All S1-S3 numbers come from simulation. Real-world detection accuracy, real speed error (T-06
  against a radar or timed reference) and adverse conditions (T-12: night, rain, glare) are **not
  yet measured**.
* Stopping-margin estimates assume constant speed. A rider who is already braking is still
  warned until their speed drops (conservative).
* Riders are also detected as `person`. They are normally on the road, not in the waiting
  zones, so the pedestrian state is unaffected, but a rider stopping on the crossing would count
  as occupancy.
* Speed and distance error grows with distance and is invalid on a sloped road. Moving the
  camera requires recalibration.
* About 14 FPS on CPU is enough for the demo. Use a GPU (`detector.device: cuda:0`) or a
  lower `process_width` for real time at higher resolutions.

## 7. Demo video and pitch deck

* Demo video (≤ 2 min): `<Google Drive link, viewable by anyone with the link>`. Script:
  [docs/demo_script.md](docs/demo_script.md)
* Pitch deck (≤ 10 slides, PDF/PPT under 50 MB): `<Google Drive link>`. Outline:
  [docs/submission_guide.md](docs/submission_guide.md)

## 8. Team

| Member | Role | Built |
|---|---|---|
| `<Name A>` | AI / video / tracking / calibration | `detection/`, `tracking/`, `geometry/`, `vehicle/` |
| `<Name B>` | Risk / warnings / dashboard / hardware | `risk/`, `warnings/`, `app/`, `hardware/`, `firmware/` |

## Repository layout

```
app/                 Streamlit dashboard (main.py + pages/ + components/)
safecross/           pipeline.py and one package per module (video, detection, tracking, geometry,
                     pedestrian, vehicle, risk, warnings, logging, hardware, visualization, simulation)
config/              settings, risk parameters, example zones and calibration
firmware/            ESP32 sketch, wiring diagram, build notes
scripts/             sample-video generator, headless runner, evaluation, detector check, diagram
tests/               pytest suite (rules, stopping distance, pedestrian states, serial protocol, pipeline)
data/                synthetic sample videos + annotations, data README
models/              model README (weights downloaded, not committed)
docs/                architecture, calibration guide, demo script, parts and costs, test results,
                     traceability, submission guide
outputs/             generated logs and videos (git-ignored)
```
