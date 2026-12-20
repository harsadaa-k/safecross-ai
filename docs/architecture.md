# SafeCross AI: architecture

## Processing pipeline (Section 5, 6.1)

```
VIDEO SOURCE (file / USB camera)                      safecross/video/source.py, frame_manager.py
        |
        v
[Camera-motion check] -> invalidates calibration      safecross/geometry/camera_motion.py
        |
        v
[Object detector: person + motorcycle]                safecross/detection/detector.py, class_filter.py
        |
        v
[Tracker: temporary IDs + short histories]            safecross/tracking/tracker.py, track_history.py
        |
        +---------------------------+
        v                           v
[Pedestrian state engine]    [Vehicle motion engine]  safecross/pedestrian/state_estimator.py
 zones + persistence          calibration + history   safecross/vehicle/motion_estimator.py, speed_estimator.py
        |                           |                 safecross/geometry/zones.py, calibration.py, distance.py
        +-------------+-------------+
                      v
             [Risk assessment engine]                 safecross/risk/stopping_distance.py, risk_engine.py
                      v
             [Warning state manager]                  safecross/warnings/rules.py, message_builder.py, state_manager.py
                      |
          +-----------+-----------+
          v                       v
 [Dashboard / event log]   [Virtual rider sign]       app/*, safecross/logging/event_logger.py,
                                                      app/components/virtual_sign.py

 Future work (designed, not built, off by default):
   [Hardware adapter] -> [ESP32 roadside sign]        safecross/hardware/*, firmware/esp32_safecross/
```

`safecross/pipeline.py` (`SafeCrossPipeline.process`) runs one frame through these modules in
order and returns a `FrameResult`. `run_video()` drives a whole file or camera stream.

## Module boundaries (Section 9.1)

| Package | Owns | Does not contain |
|---|---|---|
| `app/` | Streamlit pages and widgets only | detection, risk formulas |
| `safecross/pipeline.py` | module ordering, `FrameResult` assembly, stats | UI, firmware |
| `detection/` | model loading, inference, class filtering | pedestrian-state rules |
| `tracking/` | temporary track IDs, coordinate history | physical units |
| `geometry/` | zones, homography calibration, distances, camera-motion check | warning text |
| `pedestrian/` | WAITING/ENTERING/CROSSING/EXITING/CLEAR/UNKNOWN logic | vehicle speed |
| `vehicle/` | direction, speed, distance, validity | dashboard widgets |
| `risk/` | stopping distance and margin, risk level, explanation | serial code |
| `warnings/` | code table, safe messages, hysteresis, `WarningEvent` | YOLO inference |
| `logging/` | JSONL/CSV event records (no images) | decisions |
| `hardware/` | JSON-line protocol, serial client with reconnect | AI or risk decisions |
| `simulation/` | synthetic scene and scenarios for tests and demo | production logic |
| `visualization/` | frame annotation | decisions |

## Data contracts (Section 10)

Defined as dataclasses in `safecross/types.py`:

* `Detection`: `class_name`, `confidence`, `bbox_xyxy`
* `Track`: `track_id`, `class_name`, `bbox_xyxy`, `centroid_px`, `foot_px`, `timestamp_s`, `history`
* `PedestrianSummary`: scene `state`, per-track states, `reason`
* `VehicleEstimate`: `speed_kmh`, `distance_m`, `closing_speed_kmh`, `measurement_valid`, `invalid_reason`,
  `stopping_distance_m`, `stopping_margin_m`, `direction`, `in_monitor_area`
* `RiskAssessment`: `level`, `scenario`, `reason`, `candidate_warning`, `critical_vehicle`, `factors`
* `WarningEvent`: `event_id`, `timestamp`, `warning_code`, `priority`, `message`, `reason`, measured values, latency
* `FrameResult`: everything above plus `annotated_frame`, `calibration_valid`, `processing_ms`, `fps`

`FrameResult.to_dict()` produces the JSON shape from Section 10.2.

## Key design decisions

1. **Foot point, not centroid.** Zones and the ground-plane mapping use the bottom-centre of each
   box, which is where the person or wheel touches the road. The homography is only valid for
   points on the road plane.
2. **Speed by regression.** Speed is the least-squares slope of ground position over a 1 s
   window. This is much less sensitive to box jitter than a two-point difference. It is only
   reported when the track has 6 or more samples spanning at least 0.4 s, the ground contact is
   visible (box not cut by the frame edge), the calibration is valid and the value is plausible.
3. **Closing speed decides "approaching".** The rate of change of distance to the crossing
   polygon (ground metres when calibrated, pixels otherwise) gives the direction. Pixel rates are
   never converted to units.
4. **Two levels of persistence.** Zone changes need `confirm_frames` consecutive frames.
   Warnings need `raise_confirm_frames` to escalate and `clear_confirm_s` plus `min_hold_s` to
   clear, so one missed detection cannot clear a warning.
5. **Never claim clearance without evidence.** A track lost inside the crossing gives UNKNOWN for
   `occlusion_hold_s`. A crossing polygon outside the frame, or a detector failure, gives UNKNOWN.
   A camera move invalidates the calibration.
6. **Display only mirrors the decision.** The on-screen virtual rider sign shows the short sign
   text, one lamp (red = HIGH, blinking; amber = MEDIUM, blinking when UNCERTAIN; blue =
   monitoring/clear; never green) and an alert tone for CROSSING_OCCUPIED. It makes no decisions.
   The future-work ESP32 sign follows the same rule: the PC sends on change plus a 2 s heartbeat,
   and the firmware falls back to "SYSTEM NOT CONNECTED" after 5 s of silence.
7. **Operator overrides do not touch the documented defaults.** The Setup page writes
   `config/*.local.yaml`, `config/crossing_zones.json` and `config/calibration.json`. All of them
   are git-ignored and merged over the defaults at load time.
