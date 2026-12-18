# Demo script (up to 2 minutes, Section 18)

Goal: show the problem, the **running** software (not slides), the measured result and the
limits. Record the screen with OBS or Xbox Game Bar at 1080p.

## Preparation (before recording)

```powershell
.venv\Scripts\Activate.ps1
python scripts/generate_sample_videos.py   # if the clips are missing
python scripts/evaluate.py                 # refresh docs/test_results.md
streamlit run app/main.py
```

Optional hardware: flash the ESP32, plug it in, tick **Send warnings over serial** and choose the
port under Options on the Monitor page. The OLED should read SYSTEM NOT CONNECTED before you press Start.

## Shot list

| Time | Show | Say (suggested) |
|---|---|---|
| 0:00-0:15 | Monitor page, before Start | "At busy crossings, riders and pedestrians often see each other too late. SafeCross AI watches a crossing with one camera and warns approaching two-wheeler riders according to what is actually happening." |
| 0:15-0:35 | Monitor, demo all scenarios, Start. S3 part. | "Crossing empty, a rider at about 60 km/h. The system tracks the rider, measures speed and distance through a calibrated ground plane, and issues REDUCE SPEED - CROSSING AHEAD." Point at the vehicle table and the risk explanation. |
| 0:35-0:55 | S1 part (t≈21 s) | "Now a pedestrian is waiting. The approaching rider's estimated stopping margin is too small, so the advance caution says PEDESTRIAN AHEAD - SLOW DOWN." |
| 0:55-1:20 | S2 part (t≈39-46 s), ESP32 if available | "The pedestrian steps into the crossing while the rider is still approaching. Risk becomes HIGH and the rider-facing warning is PEDESTRIAN CROSSING - SLOW / STOP SAFELY, mirrored to the display and buzzer. The pedestrian is never told to run or turn back." |
| 1:20-1:30 | Clear-down | "When the conflict ends, the warning clears only after a confirmation period. No flicker, and no 'safe to cross' message." |
| 1:30-1:45 | Untick *Use calibration*, start S2 again briefly, or unplug the ESP32 | "Without calibration it never invents a speed: values show n/a and it falls back to cautious presence-based logic. Unplug the display and the dashboard keeps running." |
| 1:45-2:00 | Events & results → Measured test results | "On our scenario suite all S1-S3 checks pass, with about 1.5 km/h mean speed error and 0.1 s confirmation latency. These are simulation numbers. Validation on real crossing footage is our next step." |

## Honesty checklist for the video

* Say clearly that the demo clips are **synthetic** and that the boxes come from ground truth.
* If you show real footage with YOLO, say what it is and where it came from.
* Do not claim crash reduction or certified safety.
