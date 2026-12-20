"""On-screen virtual rider sign: the software stand-in for a roadside warning display.

It shows what a physical sign would show for the current warning: short rider-facing text,
red / amber / blue lamps (deliberately no green, as there is never a "safe to cross" state) and
an alert tone for the high-priority CROSSING_OCCUPIED warning. Display only: the decision is
made by the warning engine, never here.
"""
from __future__ import annotations

import html

import streamlit.components.v1 as components

from safecross.types import FrameResult
from safecross.warnings.rules import rule

# Lamp and animation per warning code, matching the lamp table in docs/architecture.md.
LAMPS = {
    "CROSSING_OCCUPIED": ("red", "blink-fast"),
    "ADVANCE_CAUTION": ("amber", ""),
    "SPEED_CAUTION": ("amber", ""),
    "UNCERTAIN": ("amber", "blink-fast"),
    "CLEAR": ("blue", ""),
    "IDLE": ("blue", ""),
}

SIGN_CSS = """
<style>
.vs {background:#0d1117; border:6px solid #2b2f36; border-radius:14px; padding:14px 16px 12px;
     box-shadow: inset 0 0 18px rgba(0,0,0,.8); margin-bottom:8px;}
.vs .hdr {display:flex; justify-content:space-between; align-items:center; white-space:nowrap; gap:6px; color:#8b949e;
          font-size:.68rem; letter-spacing:.12em; text-transform:uppercase; margin-bottom:10px;}
.vs .live {color:#3fb950;}
.vs .live.off {color:#8b949e;}
.vs .lamps {display:flex; gap:12px; justify-content:center; margin-bottom:12px;}
.vs .lamp {width:30px; height:30px; border-radius:50%; background:#22262c; border:2px solid #111;}
.vs .lamp.on.red {background:#ff3b30; box-shadow:0 0 16px 4px rgba(255,59,48,.75);}
.vs .lamp.on.amber {background:#ffb000; box-shadow:0 0 16px 4px rgba(255,176,0,.7);}
.vs .lamp.on.blue {background:#2f81f7; box-shadow:0 0 16px 4px rgba(47,129,247,.65);}
.vs .lamp.blink-fast {animation: vsblink .5s steps(1) infinite;}
@keyframes vsblink {50% {opacity:.15; box-shadow:none;}}
.vs .text {font-family:'Courier New',monospace; font-weight:700; text-align:center; font-size:.95rem; overflow-wrap:normal; word-break:keep-all;
           line-height:1.25; min-height:3.4rem; display:flex; align-items:center; justify-content:center;
           text-transform:uppercase; letter-spacing:0;}
.vs .text.red {color:#ff5a4f;} .vs .text.amber {color:#ffb000;} .vs .text.blue {color:#79b8ff;}
.vs .ftr {display:flex; flex-wrap:wrap; justify-content:space-between; gap:2px 6px; color:#8b949e; font-size:.68rem; margin-top:8px;}
.vs .tone {color:#ff5a4f; font-weight:700;}
</style>
"""


def sign_html(code: str, live: bool = True) -> str:
    """HTML for the sign in state ``code``. ``live=False`` shows an idle, unpowered sign."""
    r = rule(code)
    colour, anim = LAMPS.get(code, ("amber", "blink-fast"))
    lamps = "".join(
        f'<div class="lamp {c}{" on " + anim if live and c == colour else ""}"></div>'
        for c in ("red", "amber", "blue"))
    text = r.short_message if live else "SIGN OFF"
    tone = '<span class="tone">&#128266; ALERT TONE</span>' if live and r.buzzer else "<span></span>"
    status = '<span class="live">&#9679; LIVE</span>' if live else '<span class="live off">&#9675; IDLE</span>'
    return (f'<div class="vs"><div class="hdr"><span>Rider sign</span>{status}</div>'
            f'<div class="lamps">{lamps}</div>'
            f'<div class="text {colour if live else ""}">{html.escape(text)}</div>'
            f'<div class="ftr"><span>{html.escape(r.priority)} priority</span>{tone}</div></div>')


def frame_sign_html(r: FrameResult) -> str:
    return sign_html(r.warning.code, live=True)


_BEEP = """
<script>
(function () {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    [0, 0.25, 0.5].forEach(function (t) {
      const o = ctx.createOscillator(), g = ctx.createGain();
      o.type = 'square'; o.frequency.value = 1800;
      g.gain.setValueAtTime(0.0001, ctx.currentTime + t);
      g.gain.exponentialRampToValueAtTime(0.15, ctx.currentTime + t + 0.01);
      g.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + t + 0.15);
      o.connect(g); g.connect(ctx.destination);
      o.start(ctx.currentTime + t); o.stop(ctx.currentTime + t + 0.16);
    });
  } catch (e) {}
})();
</script>
"""


def play_alert_tone(placeholder, nonce: int) -> None:
    """Three short beeps in the browser (the buzzer pattern). ``nonce`` forces a fresh iframe."""
    with placeholder.container():
        components.html(f"<!-- {nonce} -->{_BEEP}", height=0)
