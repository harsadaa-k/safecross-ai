# ESP32 warning display (future work, Section 11)

> **Status: designed, not built.** The submitted prototype is software-only and shows the same
> warning on the on-screen virtual rider sign (`app/components/virtual_sign.py`).

A tabletop demonstration unit that **mirrors** the warning chosen by the laptop
application. It does not detect anything or decide risk on its own. A 0.96"/1.3"
OLED is for demonstration only. It is far too small to be a roadside sign.

![wiring](wiring_diagram.png)

## Parts

| Part | Qty | Notes |
|---|---|---|
| ESP32 DevKit (ESP32-WROOM-32) | 1 | USB serial to the laptop |
| SSD1306 128x64 I2C OLED (0.96" or 1.3") | 1 | 3.3 V module, address 0x3C (some are 0x3D) |
| Active buzzer, 5 V | 1 | Driven through an NPN transistor, not straight from the GPIO |
| NPN transistor (2N2222 / BC547) + 1 kΩ base resistor | 1 | Low-side switch for the buzzer |
| LEDs: red, amber, blue + 220 Ω resistors | 3 | No green LED on purpose: the unit must never signal "safe" |
| Breadboard, jumper wires, USB cable | - | |

See `docs/parts_and_costs.md` for indicative costs.

## Wiring

| ESP32 pin | Connects to |
|---|---|
| 3V3 | OLED VCC |
| GND | OLED GND, LED cathodes, transistor emitter, buzzer (-) via transistor (common ground) |
| GPIO21 (SDA) | OLED SDA |
| GPIO22 (SCL) | OLED SCL |
| GPIO25 | 1 kΩ → NPN base; collector → buzzer (-); buzzer (+) → 5V (VIN) |
| GPIO26 | 220 Ω → red LED anode |
| GPIO27 | 220 Ω → amber LED anode |
| GPIO14 | 220 Ω → blue LED anode |

Check the voltage and pin order printed on your OLED module before you connect it.
Keep the GPIO current within the ESP32 ratings (about 20 mA per LED with 220 Ω at 3.3 V
is fine). Do not drive the buzzer directly from a GPIO pin.

## Build and flash

1. Install the Arduino IDE 2.x and the **esp32 by Espressif** board package.
2. Library Manager: install **Adafruit SSD1306**, **Adafruit GFX Library** and **ArduinoJson** (v7).
3. Open `esp32_safecross.ino`, select *ESP32 Dev Module* and the right COM port, then upload.
4. Open the Serial Monitor at 115200 baud (newline line ending). It should print
   `{"status":"ready",...}` and the OLED should read **SYSTEM NOT CONNECTED**.
5. Paste a test line:
   `{"type":"warning","code":"CROSSING_OCCUPIED","message":"PEDESTRIAN CROSSING SLOW/STOP","priority":"HIGH","buzzer":1,"seq":1}`.
   You should see the message, a blinking red LED and the buzzer pattern. After 5 s with no
   further line the unit falls back to **SYSTEM NOT CONNECTED**.
6. Close the Serial Monitor, because only one program can hold the port. Then run the app with
   hardware enabled (`config/settings.yaml → hardware.enabled: true, port: COMx`, or choose the
   port on the dashboard's Live Monitor page, or run `python scripts/run_headless.py --serial-port COMx`).

## Behaviour

| Code | OLED | LEDs | Buzzer |
|---|---|---|---|
| (start-up / >5 s without data) | SYSTEM NOT CONNECTED | amber slow blink | off |
| IDLE | MONITORING | blue | off |
| CLEAR | CROSSING CLEAR | blue | off |
| ADVANCE_CAUTION | PEDESTRIAN AHEAD SLOW DOWN | amber | off |
| SPEED_CAUTION | REDUCE SPEED | amber | off |
| UNCERTAIN | CAUTION CHECK ROAD | amber fast blink | off |
| CROSSING_OCCUPIED | PEDESTRIAN CROSSING SLOW/STOP (framed) | red fast blink | 3 beeps / 1.5 s |

Malformed JSON, unknown codes and empty messages are ignored. The previous state stays and
an `{"error":...}` line is sent back. Valid lines are acknowledged with `{"ack":seq,...}`.
The PC re-sends the current state every 2 s as a heartbeat.
