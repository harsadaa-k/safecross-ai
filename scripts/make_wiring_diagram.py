"""Render firmware/esp32_safecross/wiring_diagram.png (schematic-style, matplotlib)."""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def box(ax, x, y, w, h, title, colour, lines=()):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.15", fc=colour, ec="#333", lw=1.5))
    ax.text(x + w / 2, y + h - 0.35, title, ha="center", va="top", fontsize=11, weight="bold")
    for i, t in enumerate(lines):
        ax.text(x + 0.15, y + h - 0.8 - i * 0.36, t, ha="left", va="top", fontsize=8.5, family="monospace")


def wire(ax, pts, colour, label=None, lx=None, ly=None):
    xs, ys = zip(*pts)
    ax.plot(xs, ys, color=colour, lw=2.2, solid_capstyle="round")
    ax.plot([xs[0], xs[-1]], [ys[0], ys[-1]], "o", color=colour, ms=4)
    if label:
        ax.text(lx if lx is not None else (xs[0] + xs[-1]) / 2, ly if ly is not None else ys[0] + 0.12, label,
                fontsize=8, color=colour, ha="center", weight="bold")


def main():
    fig, ax = plt.subplots(figsize=(13, 7.5), dpi=130)
    ax.set_xlim(0, 13)
    ax.set_ylim(0, 7.5)
    ax.axis("off")
    ax.set_title("SafeCross AI: ESP32 warning display wiring (tabletop prototype)", fontsize=13, weight="bold")

    box(ax, 0.3, 2.3, 2.2, 2.5, "Laptop", "#e8eef7", ["SafeCross app", "USB serial", "115200 baud", "JSON lines"])
    box(ax, 3.6, 1.6, 3.0, 5.0, "ESP32 DevKit", "#dfe9df",
        ["3V3", "GND", "GPIO21 SDA", "GPIO22 SCL", "GPIO25 BUZZER", "GPIO26 RED", "GPIO27 AMBER", "GPIO14 BLUE",
         "VIN (5V USB)"])
    box(ax, 8.6, 4.9, 3.9, 2.0, "SSD1306 OLED 128x64 (0x3C)", "#f3f0e2", [])
    for yy, t in [(6.1, "VCC"), (5.9, "GND"), (5.7, "SDA"), (5.5, "SCL")]:
        ax.text(8.75, yy, t, fontsize=8.5, family="monospace", va="center")
    box(ax, 8.6, 2.45, 3.9, 2.1, "Buzzer driver", "#f6e6e6", ["GPIO25-1k-NPN base", "collector-buzzer(-)",
                                                              "buzzer(+)-5V, emitter-GND"])
    box(ax, 8.6, 0.2, 3.9, 2.05, "Status LEDs (no green)", "#efe6f6", ["GPIO26-220R-RED", "GPIO27-220R-AMBER",
                                                                       "GPIO14-220R-BLUE", "cathodes -> GND"])

    wire(ax, [(2.5, 3.6), (3.6, 3.6)], "#444", "USB", ly=3.75)
    P = {n: 5.72 - i * 0.36 for i, n in enumerate(["3V3", "GND", "SDA", "SCL", "G25", "G26", "G27", "G14", "5V"])}
    wire(ax, [(6.6, P["3V3"]), (7.6, P["3V3"]), (7.6, 6.1), (8.6, 6.1)], "#c0392b", "3V3", lx=7.0, ly=P["3V3"] + 0.08)
    wire(ax, [(6.6, P["GND"]), (7.8, P["GND"]), (7.8, 5.9), (8.6, 5.9)], "#111", "GND", lx=7.0, ly=P["GND"] + 0.08)
    wire(ax, [(6.6, P["SDA"]), (8.0, P["SDA"]), (8.0, 5.7), (8.6, 5.7)], "#2471a3", "SDA", lx=7.0, ly=P["SDA"] + 0.08)
    wire(ax, [(6.6, P["SCL"]), (8.2, P["SCL"]), (8.2, 5.5), (8.6, 5.5)], "#d68910", "SCL", lx=7.0, ly=P["SCL"] + 0.08)
    wire(ax, [(6.6, P["G25"]), (8.6, P["G25"])], "#8e44ad", "GPIO25", lx=7.0, ly=P["G25"] + 0.08)
    wire(ax, [(6.6, P["G26"]), (7.9, P["G26"]), (7.9, 1.37), (8.6, 1.37)], "#e74c3c", "GPIO26", lx=7.0, ly=P["G26"] + 0.08)
    wire(ax, [(6.6, P["G27"]), (7.7, P["G27"]), (7.7, 1.01), (8.6, 1.01)], "#f39c12", "GPIO27", lx=7.0, ly=P["G27"] + 0.08)
    wire(ax, [(6.6, P["G14"]), (7.5, P["G14"]), (7.5, 0.65), (8.6, 0.65)], "#2e86c1", "GPIO14", lx=7.0, ly=P["G14"] + 0.08)
    wire(ax, [(6.6, P["5V"]), (8.1, P["5V"]), (8.1, 2.9), (8.6, 2.9)], "#c0392b", "5V", lx=7.0, ly=P["5V"] + 0.08)

    ax.text(0.3, 0.3, "Common ground for all modules.\nCheck your OLED's voltage and pin order.\n"
                      "Never drive the buzzer straight from a GPIO.\nPrototype only: an OLED is not a roadside display.",
            fontsize=8.5, color="#555")
    out = ROOT / "firmware" / "esp32_safecross" / "wiring_diagram.png"
    fig.savefig(out, bbox_inches="tight")
    print(f"wrote {out}")


if __name__ == "__main__":
    sys.exit(main())
