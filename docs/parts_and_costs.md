# Parts and indicative costs (future work, Section 11.1)

**The submitted prototype is software-only and needs no extra parts (cost ₹0 beyond a laptop).**
The warning is shown on the on-screen virtual rider sign. The list below is the planned
tabletop ESP32 sign, kept as future work. It was not built for this submission.

Prices are **approximate Indian retail prices for hobby components (late 2026)**. Check them with
your supplier before you submit. The laptop and USB camera are assumed to already belong to the team.

| Component | Qty | Purpose | Approx. cost (INR) |
|---|---|---|---|
| ESP32 DevKit V1 (ESP32-WROOM-32) | 1 | Receives warning commands over USB serial, drives outputs | 350-500 |
| 0.96" SSD1306 I2C OLED 128x64 (or 1.3" SH1106) | 1 | Shows the warning text (tabletop only) | 150-350 |
| Active buzzer 5 V | 1 | Audible indication for HIGH priority | 20-40 |
| NPN transistor (2N2222 / BC547) + 1 kΩ resistor | 1 | Buzzer driver | 10 |
| LEDs (red, amber, blue) + 3 × 220 Ω resistors | 3 | Status indication (deliberately no green) | 15-30 |
| Breadboard (400/830 tie-point) | 1 | Assembly | 60-120 |
| Jumper wires (M-M, M-F) | 1 set | Wiring | 60-100 |
| Micro-USB / USB-C data cable | 1 | Power and serial | 80-150 |
| **Total (future tabletop sign)** | | | **≈ 750-1,300** |
| USB webcam 1080p (only if live camera input is needed) | 1 | FR-01 live source | 1,000-2,500 |

## Not part of the prototype (future deployment, Section 11.4)

A real installation would need a weatherproof IP camera, an edge computer (for example an
industrial PC or Jetson-class device), a suitably sized high-brightness VMS/LED sign, approved
power and network, a site survey, road-authority approval and maintenance. These costs depend
heavily on the site, are not estimated here, and are outside the hackathon scope.
