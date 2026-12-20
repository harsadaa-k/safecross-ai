"""Build the SafeCross AI idea-submission deck and pitch deck (python-pptx).

    python submission/build/make_decks.py

Writes submission/SafeCross_AI_Idea_Submission.pptx and submission/SafeCross_AI_Pitch_Deck.pptx.
"""
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

HERE = Path(__file__).resolve().parent
OUT = HERE.parent

# ---------------------------------------------------------------- palette (from the reference deck)
BG = RGBColor(0xF5, 0xF7, 0xFC)
NAVY = RGBColor(0x17, 0x37, 0x5E)
TEAL = RGBColor(0x10, 0x8A, 0x88)
INK = RGBColor(0x1F, 0x23, 0x29)
MUTED = RGBColor(0x4A, 0x5A, 0x70)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
T_TEAL = (RGBColor(0xDF, 0xF0, 0xEE), RGBColor(0x7C, 0xC0, 0xBB))   # fill, border
T_GREY = (RGBColor(0xE8, 0xEC, 0xF1), RGBColor(0x93, 0xA3, 0xB8))
T_GREEN = (RGBColor(0xE0, 0xF0, 0xEA), RGBColor(0x7C, 0xC0, 0xA0))
T_PLAIN = (RGBColor(0xF1, 0xF2, 0xF3), RGBColor(0xC0, 0xC4, 0xC8))
RED = RGBColor(0xD0, 0x31, 0x2D)
AMBER = RGBColor(0xE0, 0x8A, 0x00)
BLUE = RGBColor(0x2F, 0x6F, 0x9F)
PURPLE = RGBColor(0x8A, 0x5C, 0xC4)
FONT = "Arial"
TINTS = [T_TEAL, T_GREY, T_GREEN, T_GREY]

W, H = 13.333, 7.5


# ---------------------------------------------------------------- primitives
def _run(p, text, size=14, bold=False, color=INK, italic=False):
    r = p.add_run()
    r.text = text
    f = r.font
    f.name, f.size, f.bold, f.italic = FONT, Pt(size), bold, italic
    f.color.rgb = color
    return r


def text(slide, x, y, w, h, paras, size=14, color=INK, bold=False, align=PP_ALIGN.LEFT,
         anchor=MSO_ANCHOR.TOP, space_after=0, margin=0.0, name=None, line=None):
    """paras: list of str | list[(text, {opts})]. Each item is one paragraph."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        tb.name = name
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    m = Inches(margin)
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = m
    if isinstance(paras, str):
        paras = [paras]
    for i, para in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_after = Pt(space_after)
        if line:
            p.line_spacing = line
        runs = [(para, {})] if isinstance(para, str) else para
        for t, o in runs:
            _run(p, t, o.get("size", size), o.get("bold", bold), o.get("color", color), o.get("italic", False))
    return tb


def box(slide, x, y, w, h, fill, border=None, radius=0.12, shape=MSO_SHAPE.ROUNDED_RECTANGLE, bw=1.5, name=None):
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        s.name = name
    s.fill.solid()
    s.fill.fore_color.rgb = fill
    if border is None:
        s.line.fill.background()
    else:
        s.line.color.rgb = border
        s.line.width = Pt(bw)
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        s.adjustments[0] = min(0.5, radius / min(w, h))
    s.shadow.inherit = False
    s.text_frame.text = ""
    return s


def circle(slide, x, y, d, fill, label="", size=14, color=WHITE):
    s = box(slide, x, y, d, d, fill, shape=MSO_SHAPE.OVAL)
    tf = s.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    _run(p, label, size, True, color)
    return s


def arrow(slide, x1, y1, x2, y2, color=MUTED, width=2):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.rgb = color
    c.line.width = Pt(width)
    ln = c.line._get_or_add_ln()
    tail = ln.makeelement(qn("a:tailEnd"), {"type": "triangle", "w": "med", "len": "med"})
    ln.append(tail)
    return c


def bullets(slide, x, y, w, h, items, size=14, gap=6, color=INK, label=NAVY):
    """Teal square bullets as in the reference. items: str or (bold_label, rest)."""
    paras = []
    for it in items:
        runs = [("\u25A0  ", {"color": TEAL, "size": size - 3})]
        if isinstance(it, tuple):
            runs += [(it[0], {"bold": True, "color": label}), (it[1], {})]
        else:
            runs += [(it, {})]
        paras.append(runs)
    return text(slide, x, y, w, h, paras, size=size, color=color, space_after=gap)


def band(slide, x, y, w, h, head, body, size=15):
    box(slide, x, y, w, h, NAVY, radius=0.18)
    paras = []
    if head:
        paras.append([(head, {"bold": True, "size": size})])
    paras.append([(body, {"size": size})])
    text(slide, x + 0.3, y, w - 0.6, h, paras, color=WHITE, align=PP_ALIGN.CENTER,
         anchor=MSO_ANCHOR.MIDDLE, space_after=3)


def card(slide, x, y, w, h, tint, title=None, num=None, body=None, items=None, size=13,
         title_size=17, center_title=False, kicker=None):
    box(slide, x, y, w, h, tint[0], tint[1])
    ty = y + 0.18
    if kicker:
        text(slide, x + 0.2, ty, w - 0.4, 0.3, kicker, size=11, bold=True, color=TEAL, align=PP_ALIGN.CENTER)
        ty += 0.35
    tx = x + 0.22
    if num is not None:
        circle(slide, x + 0.2, ty + 0.02, 0.4, TEAL, str(num), 13)
        tx = x + 0.72
    th = 0
    if title:
        lines = 2 if len(title) > (x + w - tx - 0.18) * 7.5 * 17 / title_size else 1
        th = 0.32 * lines * title_size / 17 + 0.08
        text(slide, tx, ty, x + w - tx - 0.18, th, title, size=title_size, bold=True, color=NAVY,
             align=PP_ALIGN.CENTER if center_title else PP_ALIGN.LEFT)
    by = ty + max(th, 0.45 if num is not None else 0) + 0.08
    if body:
        text(slide, x + 0.22, by, w - 0.44, y + h - by - 0.1, body, size=size, color=INK)
    if items:
        bullets(slide, x + 0.22, by, w - 0.44, y + h - by - 0.1, items, size=size, gap=5)


def new_slide(prs, title, num, foot=None, brand=True):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    s.background.fill.solid()
    s.background.fill.fore_color.rgb = BG
    if brand:
        text(s, 0.45, 0.3, 2.6, 0.5, "SafeCross AI", size=20, bold=True, color=TEAL)
    if title:
        text(s, 2.6, 0.22, W - 5.2, 0.8, title, size=36, bold=True, color=NAVY, align=PP_ALIGN.CENTER,
             anchor=MSO_ANCHOR.MIDDLE, name="Title")
    if foot:
        text(s, 0.45, H - 0.48, W - 2, 0.32, foot, size=11, color=MUTED, bold=False,
             name="Footnote").text_frame.paragraphs[0].runs[0].font.italic = True
    text(s, W - 0.9, H - 0.52, 0.5, 0.35, str(num), size=16, bold=True, color=NAVY, align=PP_ALIGN.RIGHT)
    return s


def picture(slide, path, x, y, w=None, h=None, border=NAVY):
    pic = slide.shapes.add_picture(str(path), Inches(x), Inches(y),
                                   Inches(w) if w else None, Inches(h) if h else None)
    pic.line.color.rgb = border
    pic.line.width = Pt(1.5)
    return pic


# ---------------------------------------------------------------- shared content
THEME = "Protecting Two-Wheeler Riders and Pedestrians"
ONE_LINER = ("A camera-based system that watches a zebra crossing, works out whether an approaching "
             "two-wheeler can still stop for a pedestrian, and shows riders a warning that fits what "
             "is happening right now.")
SCENARIOS = [
    ("S1", "Pedestrian waiting + rider approaching too fast", "PEDESTRIAN AHEAD - SLOW DOWN", AMBER, "Medium"),
    ("S2", "Pedestrian in the crossing + rider approaching", "PEDESTRIAN CROSSING - SLOW / STOP SAFELY", RED, "High + tone"),
    ("S3", "Crossing empty + rider above speed criterion", "REDUCE SPEED - CROSSING AHEAD", AMBER, "Medium"),
    ("S4", "Conflict over, clear state confirmed", "CROSSING CLEAR, then MONITORING", BLUE, "Low"),
    ("?", "Detection, tracking or calibration unreliable", "CAUTION - CHECK ROAD AHEAD", PURPLE, "Medium"),
]


# ---------------------------------------------------------------- slides
def s_title(prs, num):
    s = new_slide(prs, None, num, brand=False)
    text(s, 0.75, 0.45, 11.8, 0.7, "ROAD SAFETY INNOVATION CHALLENGE & HACKATHON 2027", size=26, bold=True, color=NAVY)
    text(s, 0.75, 1.1, 9.5, 0.5, [[("Build a solution that makes Indian roads safer", {}),
                                   ("   |   ", {"color": MUTED}), ("IIT Madras", {})]],
         size=20, bold=True, color=TEAL)
    items = [
        ("Theme \u2013 ", THEME),
        ("Project Name \u2013 ", "SafeCross AI"),
        ("Problem Statement \u2013 ", "At zebra crossings, two-wheeler riders often see a waiting or crossing "
                                      "pedestrian too late to stop safely, and fixed signs say the same thing all day."),
        ("Proposed Idea \u2013 ", "An AI camera system that measures each rider's approach and stopping margin and "
                                  "shows a context-aware warning on a rider-facing sign."),
        ("Road Users & Place \u2013 ", "Pedestrians and two-wheeler riders at an urban, unsignalised zebra crossing."),
        ("Category \u2013 ", "Road Safety | Computer Vision | Software"),
        ("Team Name \u2013 ", "Code Clashers"),
    ]
    bullets(s, 0.75, 2.0, 7.4, 4.9, items, size=16, gap=9)
    # right: flow sketch on a soft hexagon
    hexa = box(s, 8.4, 1.75, 4.5, 4.9, RGBColor(0xEC, 0xEF, 0xF4), shape=MSO_SHAPE.HEXAGON)
    hexa.rotation = 90
    nodes = [(9.15, 2.15, NAVY, "PED", "Pedestrian", "waiting / crossing"),
             (11.35, 2.15, TEAL, "2W", "Rider", "speed, distance")]
    for x, y, c, lab, t1, t2 in nodes:
        circle(s, x, y, 0.85, c, lab, 15)
        text(s, x - 0.55, y + 0.9, 1.95, 0.3, t1, size=15, bold=True, color=NAVY, align=PP_ALIGN.CENTER)
        text(s, x - 0.55, y + 1.2, 1.95, 0.3, t2, size=12, color=MUTED, align=PP_ALIGN.CENTER)
    circle(s, 10.25, 3.85, 0.85, TEAL, "AI", 18)
    arrow(s, 9.75, 3.55, 10.35, 3.95)
    arrow(s, 11.65, 3.55, 11.05, 3.95)
    text(s, 11.2, 3.85, 1.9, 0.9, [[("Risk engine", {"bold": True, "size": 17, "color": NAVY})],
                                   [("stopping margin", {"size": 14, "color": MUTED})]], size=14)
    arrow(s, 10.67, 4.72, 10.67, 5.2)
    circle(s, 10.25, 5.25, 0.85, RED, "!", 24)
    text(s, 11.2, 5.25, 1.9, 0.9, [[("Rider sign", {"bold": True, "size": 17, "color": NAVY})],
                                   [("warning now", {"size": 14, "color": MUTED})]], size=14)
    return s


def s_problem(prs, num):
    s = new_slide(prs, "THE PROBLEM", num,
                  foot="Statistics: 2024 Indian road deaths, as quoted in the hackathon theme brief.")
    band(s, 0.45, 1.1, W - 0.9, 0.8, None,
         "At zebra crossings, riders and pedestrians often notice each other too late, and a fixed sign "
         "cannot say what is happening at the crossing right now.", size=16)
    # stat callouts
    stats = [("46.2%", "of road deaths were\ntwo-wheeler occupants"), ("20.6%", "of road deaths were\npedestrians"),
             ("> 2/3", "of all road deaths:\nthese two groups together")]
    for i, (big, small) in enumerate(stats):
        x = 0.45 + i * 1.75
        text(s, x, 2.15, 1.7, 0.6, big, size=30, bold=True, color=RED if i < 2 else NAVY)
        text(s, x, 2.8, 1.7, 0.8, small, size=11, color=MUTED)
    cards = [
        ("Seen Too Late", "A pedestrian stepping off the kerb is spotted when the rider no longer has room to stop."),
        ("Speed vs Stopping", "At city speeds, reaction plus braking distance can exceed the road left to the crossing."),
        ("Static Signs", "\u201cZebra ahead\u201d looks the same whether the crossing is empty or full, so riders tune it out."),
    ]
    for i, (t, b) in enumerate(cards):
        card(s, 5.85 + i * 2.38, 2.1, 2.23, 2.55, TINTS[i], t, num=i + 1, body=b, size=13, title_size=15)
    box(s, 0.45, 4.95, W - 0.9, 1.9, *T_PLAIN)
    text(s, 0.75, 5.05, 3.0, 0.4, "Road users and place", size=17, bold=True, color=NAVY)
    bullets(s, 0.75, 5.5, 6.0, 1.3, [("Protected: ", "pedestrians waiting at or walking on the crossing, and "
                                                    "two-wheeler riders approaching it."),
                                     ("Place & when: ", "unsignalised urban zebra crossings (schools, markets, "
                                                        "campuses) during peak rush and low-visibility hours.")],
            size=13, gap=4)
    bullets(s, 7.0, 5.5, 5.6, 1.3, [("Operator: ", "a road-safety authority, municipality or campus that "
                                                   "installs and maintains the camera and sign."),
                                    ("Why two-wheelers: ", "fast, narrow, often hidden behind other vehicles, "
                                                           "and unprotected in a crash.")], size=13, gap=4)
    return s


def s_solution(prs, num):
    s = new_slide(prs, "PROPOSED SOLUTION", num,
                  foot="An advisory warning aid: it never says \u201csafe to cross\u201d and never instructs pedestrians.")
    cols = [
        ("Proposed Solution", T_TEAL, [
            ("Watch the Crossing", "One fixed camera views the zebra and its approach lane."),
            ("Detect & Track", "YOLOv8n finds pedestrians and two-wheelers; tracker gives temporary IDs."),
            ("Measure the Approach", "Calibrated ground plane gives speed, distance and stopping margin."),
            ("Pick the Warning", "Rules choose one context-specific rider message, held without flicker."),
            ("Show & Log It", "Rider sign for riders; operator dashboard and explainable event log."),
        ]),
        ("How It Solves the Problem", T_GREY, [
            ("Warns Before It's Too Late", "Acts on the stopping margin, not only on presence."),
            ("Message Fits the Moment", "Waiting, crossing and speeding each get a different warning."),
            ("Riders Don't Tune It Out", "The sign is quiet when nothing is happening."),
            ("Honest When Unsure", "Poor detection gives a cautious UNCERTAIN, never a false clear."),
            ("Evidence for Authorities", "Every warning is logged with its reason and numbers."),
        ]),
        ("Uniqueness and Innovation", T_GREEN, [
            ("Physics-Based Risk", "d_stop = v\u00b7t_r + v\u00b2 / 2a, compared with real distance."),
            ("Context-Aware States", "WAITING / ENTERING / CROSSING / EXITING / CLEAR / UNKNOWN."),
            ("Explainable by Design", "Each decision carries a plain-language reason."),
            ("Safety Rules in Code", "No speed without calibration; tests enforce banned phrases."),
            ("Low-Cost Retrofit", "Existing camera + laptop or edge device; no road works."),
        ]),
    ]
    for i, (head, tint, rows) in enumerate(cols):
        x = 0.45 + i * 4.2
        box(s, x, 1.15, 4.0, 5.7, *tint)
        text(s, x + 0.2, 1.3, 3.6, 0.45, head, size=19, bold=True, color=NAVY, align=PP_ALIGN.CENTER)
        paras = []
        for t, b in rows:
            paras.append([(t, {"bold": True, "color": NAVY, "size": 16})])
            paras.append([(b, {"size": 14})])
        text(s, x + 0.25, 1.9, 3.55, 4.9, paras, space_after=4)
    return s


def s_tech(prs, num):
    s = new_slide(prs, "TECHNICAL APPROACH", num,
                  foot="Runs on a laptop CPU today (Python, OpenCV, Ultralytics YOLOv8n, Streamlit). No hardware needed.")
    text(s, 0.45, 1.05, 5, 0.35, "AI PROCESSING PIPELINE", size=15, bold=True, color=TEAL)
    steps = [("Video", "File or USB / IP camera; frame pacing."),
             ("Detect", "YOLOv8n: person + motorcycle / scooter."),
             ("Track", "Temporary IDs, short history; no identity."),
             ("Crossing State", "Zones + temporal confirmation."),
             ("Risk", "Speed, distance, stopping margin."),
             ("Warn", "Escalate after N frames; hold to clear.")]
    bw, gap = 1.93, 0.17
    for i, (t, b) in enumerate(steps):
        x = 0.45 + i * (bw + gap)
        box(s, x, 1.45, bw, 1.55, *T_GREY)
        circle(s, x + 0.12, 1.57, 0.36, TEAL, str(i + 1), 12)
        text(s, x + 0.55, 1.57, bw - 0.6, 0.38, t, size=14, bold=True, color=NAVY, anchor=MSO_ANCHOR.MIDDLE)
        text(s, x + 0.15, 2.05, bw - 0.3, 0.9, b, size=12)
        if i < len(steps) - 1:
            arrow(s, x + bw + 0.01, 2.22, x + bw + gap - 0.01, 2.22)
    text(s, 0.45, 3.2, 5, 0.35, "SYSTEM ARCHITECTURE", size=15, bold=True, color=TEAL)
    blocks = [
        ("Perception", T_TEAL, ["OpenCV video input", "YOLOv8n detector (COCO)", "IoU / centroid tracker",
                                "Homography from 4+ road points"]),
        ("Risk & Warning Engine", T_GREY, ["d_stop = v\u00b7t_r + v\u00b2/(2\u00b7a_eff)",
                                           "margin = dist \u2212 d_stop \u2212 buffer", "Rule table S1\u2013S4 + UNCERTAIN",
                                           "Persistence: no flicker"]),
        ("Outputs", T_GREEN, ["Virtual rider sign (lamps + tone)", "Streamlit operator dashboard",
                              "JSONL / CSV event log", "Future: roadside LED sign"]),
    ]
    for i, (head, tint, items) in enumerate(blocks):
        x = 0.45 + i * 4.25
        box(s, x, 3.6, 3.95, 2.15, *tint)
        text(s, x + 0.25, 3.7, 3.5, 0.45, head, size=18, bold=True, color=NAVY)
        bullets(s, x + 0.25, 4.17, 3.55, 1.6, items, size=13, gap=3)
        if i < 2:
            arrow(s, x + 3.97, 4.67, x + 4.23, 4.67)
    band(s, 0.45, 5.92, W - 0.9, 0.95, "SAFETY RULES IN CODE",
         "Never \u201csafe to cross\u201d \u00b7 no pedestrian instructions \u00b7 lost track in crossing \u2192 UNKNOWN, not CLEAR "
         "\u00b7 no calibration \u2192 no km/h shown \u00b7 camera moved \u2192 calibration invalid", size=14)
    return s


def s_scenarios(prs, num, title="WARNING SCENARIOS",
                foot="Dashboard screenshot from the working software PoC (synthetic demo clip, ground-truth detections)."):
    s = new_slide(prs, title, num, foot=foot)
    for i, (code, sit, msg, col, pri) in enumerate(SCENARIOS):
        y = 1.15 + i * 1.12
        box(s, 0.45, y, 6.75, 1.0, *(T_TEAL if i % 2 == 0 else T_GREY))
        circle(s, 0.62, y + 0.2, 0.6, col, code, 14)
        text(s, 1.4, y + 0.1, 5.7, 0.35, sit, size=13, color=MUTED)
        text(s, 1.4, y + 0.42, 4.4, 0.5, msg, size=15, bold=True, color=NAVY)
        text(s, 5.75, y + 0.47, 1.35, 0.4, pri, size=12, bold=True, color=col, align=PP_ALIGN.RIGHT)
    picture(s, HERE / "dashboard_occupied.png", 7.55, 1.15, h=5.55)
    text(s, 7.55, 6.72, 5.3, 0.3, "S2 live: risk HIGH, sign red with alert tone, reason shown below the video.",
         size=11, color=MUTED)
    return s


def s_innovation(prs, num, title="INNOVATION AND UNIQUENESS"):
    s = new_slide(prs, title, num, foot="Prototype claims are limited to what is measured on the Evidence slide.")
    box(s, 0.45, 1.1, 5.75, 0.85, *T_PLAIN)
    text(s, 0.65, 1.15, 5.4, 0.75, [[("Typical crossing safety", {"bold": True, "color": MUTED, "size": 16})],
                                    [("Static signs and beacons: same message all day.", {"size": 14})]])
    arrow(s, 6.35, 1.52, 7.0, 1.52, width=2.5)
    box(s, 7.15, 1.1, 5.73, 0.85, *T_TEAL)
    text(s, 7.35, 1.15, 5.4, 0.75, [[("SafeCross AI", {"bold": True, "color": TEAL, "size": 16})],
                                    [("Reads the crossing and the rider; warns only when it matters.", {"size": 14})]])
    items = [
        ("Context-Aware Warnings", "Different message for waiting, crossing and speeding situations."),
        ("Physics-Based Margin", "Compares stopping distance with real distance to the crossing."),
        ("Honest Uncertainty", "No calibration means no speed; doubt gives UNCERTAIN, never CLEAR."),
        ("Explainable Decisions", "Every warning logs its reason, speed, distance and margin."),
        ("Rider-Facing Only", "Never says \u201csafe to cross\u201d; never tells pedestrians to run or go back."),
        ("Low-Cost Retrofit", "One camera and a laptop or edge box; works with existing CCTV views."),
    ]
    for i, (t, b) in enumerate(items):
        r, c = divmod(i, 3)
        card(s, 0.45 + c * 4.2, 2.2 + r * 1.95, 4.0, 1.75, TINTS[(i + r) % 3], t, num=i + 1, body=b,
             size=14, title_size=16)
    band(s, 0.45, 6.15, W - 0.9, 0.78, "CORE INNOVATION",
         "From a static \u201czebra ahead\u201d sign to a crossing that knows whether this rider can still stop.", size=15)
    return s


def s_evidence(prs, num, title="EVIDENCE AND RESULTS"):
    s = new_slide(prs, title, num,
                  foot="Simulated numbers check the software logic only; real-footage numbers come from one public clip.")
    # left: simulation
    box(s, 0.45, 1.1, 6.1, 3.55, *T_GREY)
    text(s, 0.7, 1.2, 5.6, 0.4, "Scenario suite (synthetic clips, ground truth)", size=16, bold=True, color=NAVY)
    stats = [("4 / 4", "scenario sequences pass,\n0 missed, 0 false"), ("1.5 km/h", "mean speed error\n(663 estimates)"),
             ("0.17 m", "mean distance\nerror"), ("0.1 s", "warning latency\nafter trigger")]
    for i, (big, small) in enumerate(stats):
        r, c = divmod(i, 2)
        x, y = 0.7 + c * 2.9, 1.7 + r * 1.45
        text(s, x, y, 2.8, 0.55, big, size=28, bold=True, color=TEAL)
        text(s, x, y + 0.6, 2.8, 0.7, small, size=12, color=MUTED)
    # right: real footage
    box(s, 6.75, 1.1, 6.13, 3.55, *T_TEAL)
    text(s, 7.0, 1.2, 5.7, 0.4, "Real footage (YOLOv8n, laptop CPU)", size=16, bold=True, color=NAVY)
    picture(s, HERE / "real_17s.png", 7.0, 1.75, w=2.85)
    bullets(s, 9.95, 1.68, 2.85, 2.9, [
        ("76% ", "of occupied frames flagged (crossing zoom)"),
        ("100% ", "never wrongly CLEAR"),
        ("0% ", "false occupied on empty zebra"),
        ("+0.6 s ", "to first occupied report"),
        ("6\u20137.6 FPS ", "on CPU")], size=13, gap=4)
    text(s, 7.0, 3.45, 2.85, 1.1, "Public Pexels clip 4834901, hand-labelled; real YOLO detections, no simulation.",
         size=10, color=MUTED)
    # bottom: limits
    box(s, 0.45, 4.85, W - 0.9, 1.95, *T_PLAIN)
    text(s, 0.7, 4.93, 6, 0.4, "Where it fails today (reported honestly)", size=16, bold=True, color=RED)
    bullets(s, 0.7, 5.38, 6.0, 1.5, [
        "Not yet tested at night, in rain or on Indian roads.",
        "In a crowd, YOLOv8n found ~5 of ~9 people on the zebra.",
        "Speed on real footage is unverified (no radar reference)."], size=13, gap=3)
    bullets(s, 6.95, 5.38, 5.8, 1.5, [
        "CPU speed is 6\u20138 FPS with zoom; an edge GPU is needed live.",
        "Needs a fixed camera; a moved camera disables speed.",
        "74 automated tests pass (rules, states, physics, pipeline)."], size=13, gap=3)
    return s


def s_feasibility(prs, num):
    s = new_slide(prs, "FEASIBILITY AND VIABILITY", num,
                  foot="Prototype cost: \u20b90 beyond a laptop. Future tabletop ESP32 sign ~\u20b9750\u20131,300; field pilot quoted per site.")
    cards = [
        ("Technical Feasibility", T_TEAL, ["Mature parts: YOLO, OpenCV, homography.",
                                           "Working end-to-end PoC with a README.",
                                           "Pretrained model; no custom training."]),
        ("Data Feasibility", T_GREY, ["Synthetic clips with exact ground truth.",
                                      "Public real clip, credited and labelled.",
                                      "No faces or plates stored; temp IDs only."]),
        ("Economic Feasibility", T_GREEN, ["Prototype: \u20b90 (open-source, laptop CPU).",
                                           "Optional future tabletop display: ~\u20b9750\u20131,300.",
                                           "Pilot reuses CCTV + edge box + LED sign."]),
        ("Deployment & Operation", T_GREEN, ["Operator: city, police or campus.",
                                            "Calibrate with 4 measured road points.",
                                            "Auto-check flags a moved camera."]),
        ("Scalability", T_TEAL, ["One config profile per crossing.",
                                 "Event logs rank risky crossings.",
                                 "Same engine for many sites."]),
        ("Safety & Compliance", T_GREY, ["Advisory only; not a traffic signal.",
                                         "Road-authority approval before pilot.",
                                         "Site validation incl. night and rain."]),
    ]
    for i, (t, tint, items) in enumerate(cards):
        r, c = divmod(i, 3)
        x, y = 0.45 + c * 4.2, 1.15 + r * 2.9
        box(s, x, y, 4.0, 2.7, *tint)
        text(s, x + 0.2, y + 0.18, 3.6, 0.45, t, size=19, bold=True, color=NAVY, align=PP_ALIGN.CENTER)
        bullets(s, x + 0.3, y + 0.8, 3.5, 1.85, items, size=15, gap=8)
    return s


def s_impact(prs, num):
    s = new_slide(prs, "ROAD SAFETY IMPACT", num,
                  foot="Impact statements describe intended outcomes; no crash reduction has been measured yet.")
    text(s, 0.45, 1.05, 5, 0.35, "EXPECTED IMPACT", size=15, bold=True, color=TEAL)
    cols = [
        ("For Pedestrians", T_TEAL, ["Riders warned while they can still stop.", "Extra protection for children "
                                     "and the elderly.", "Never told to run or turn back."]),
        ("For Two-Wheeler Riders", T_GREY, ["Early, specific warning ahead.", "Speed feedback before the zebra.",
                                            "Sign stays quiet when clear."]),
        ("For Road Authorities", T_GREEN, ["Logged near-miss style events.", "Ranks crossings that need "
                                           "redesign.", "Cheap pilot on existing CCTV."]),
    ]
    for i, (t, tint, items) in enumerate(cols):
        x = 0.45 + i * 4.2
        box(s, x, 1.45, 4.0, 2.75, *tint)
        text(s, x + 0.2, 1.6, 3.6, 0.45, t, size=19, bold=True, color=NAVY, align=PP_ALIGN.CENTER)
        bullets(s, x + 0.3, 2.2, 3.5, 1.95, items, size=15, gap=8)
    text(s, 0.45, 4.35, 6, 0.35, "HOW WE MEASURE IMPACT (PILOT KPIs)", size=15, bold=True, color=TEAL)
    ben = [("Approach Speed", "Before vs. after 85th-percentile rider speed."),
           ("Stopping Margin", "Count of negative-margin events per hour."),
           ("Near-Miss Logs", "High-risk CROSSING_OCCUPIED events logged."),
           ("Site Ranking", "Compare crossings to guide road redesign.")]
    for i, (t, b) in enumerate(ben):
        x = 0.45 + i * 3.15
        box(s, x, 4.75, 2.98, 1.05, WHITE, T_TEAL[1])
        text(s, x + 0.15, 4.8, 2.7, 0.95, [[(t, {"bold": True, "color": TEAL, "size": 15})], [(b, {"size": 13})]])
    band(s, 0.45, 6.0, W - 0.9, 0.9, "LONG-TERM VISION",
         "Every busy zebra crossing knows when a rider cannot stop in time, and says so before it is too late.", size=15)
    return s


# ---------------- pitch-only slides
def s_pitch_title(prs, num):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    s.background.fill.solid()
    s.background.fill.fore_color.rgb = NAVY
    text(s, 0.8, 0.6, 11, 0.4, "ROAD SAFETY INNOVATION CHALLENGE & HACKATHON 2027  |  IIT MADRAS", size=14,
         bold=True, color=RGBColor(0x9F, 0xD8, 0xD4))
    text(s, 0.8, 1.6, 11, 1.1, "SafeCross AI", size=60, bold=True, color=WHITE)
    text(s, 0.8, 2.75, 11.5, 1.2, "A zebra crossing that knows when a rider can no longer stop, and warns them "
                                  "before it is too late.", size=24, color=WHITE)
    for i, (big, small) in enumerate([("46.2%", "of 2024 road deaths:\ntwo-wheeler occupants"),
                                      ("20.6%", "of 2024 road deaths:\npedestrians")]):
        x = 0.8 + i * 3.2
        text(s, x, 4.35, 3, 0.7, big, size=36, bold=True, color=RGBColor(0xFF, 0x8A, 0x80))
        text(s, x, 5.05, 3, 0.7, small, size=13, color=RGBColor(0xC9, 0xD6, 0xE6))
    box(s, 8.2, 4.35, 4.3, 1.55, RGBColor(0x22, 0x4A, 0x78), radius=0.15)
    text(s, 8.45, 4.45, 3.9, 1.4, [[("Theme", {"bold": True, "color": RGBColor(0x9F, 0xD8, 0xD4), "size": 13})],
                                   [(THEME, {"size": 15})],
                                   [("Team", {"bold": True, "color": RGBColor(0x9F, 0xD8, 0xD4), "size": 13})],
                                   [("Code Clashers", {"size": 15, "bold": True})]], color=WHITE)
    text(s, 0.8, 6.7, 11, 0.4, "Advisory warning prototype. Not a certified traffic signal.", size=11,
         color=RGBColor(0xC9, 0xD6, 0xE6))
    return s


def s_novelty(prs, num):
    s = new_slide(prs, "WHAT IS NEW", num, foot="Novelty first, as the brief asks. Details on the following slides.")
    box(s, 0.45, 1.15, 5.9, 2.2, *T_PLAIN)
    text(s, 0.75, 1.3, 5.4, 2.0, [[("Today", {"bold": True, "color": MUTED, "size": 20})],
                                  [("A painted zebra and a fixed \u201cpedestrian crossing\u201d sign. Same message "
                                    "whether the crossing is empty or full, and no idea how fast the next rider is.",
                                    {"size": 16})]], space_after=6)
    arrow(s, 6.45, 2.25, 6.95, 2.25, width=3)
    box(s, 7.05, 1.15, 5.83, 2.2, *T_TEAL)
    text(s, 7.35, 1.3, 5.3, 2.0, [[("SafeCross AI", {"bold": True, "color": TEAL, "size": 20})],
                                  [("Watches the crossing and each approaching two-wheeler, computes whether it can "
                                    "still stop, and shows a warning that matches the moment.", {"size": 16})]],
         space_after=6)
    big = [("1", "Stopping margin, not presence", "Warns when distance to the zebra is less than "
                                                   "reaction + braking distance at the measured speed."),
           ("2", "Context-specific message", "Pedestrian waiting, crossing, or a speeding rider on an empty "
                                             "crossing each get their own warning."),
           ("3", "Honest about doubt", "No calibration, no speed. Lost track inside the zebra means UNKNOWN, "
                                       "never a false \u201cclear\u201d.")]
    for i, (n, t, b) in enumerate(big):
        card(s, 0.45 + i * 4.2, 3.6, 4.0, 3.25, TINTS[i], t, num=n, body=b, size=15, title_size=18)
    return s


def s_how(prs, num):
    s = new_slide(prs, "HOW IT WORKS", num, foot="Formula parameters are configurable assumptions, not certified limits.")
    flow = [("CAM", "Camera", "views zebra + approach lane", NAVY),
            ("AI", "Detect + track", "pedestrians, two-wheelers", TEAL),
            ("km/h", "Measure", "speed, distance, margin", TEAL),
            ("!", "Warn", "rider sign + dashboard + log", RED)]
    for i, (lab, t, b, c) in enumerate(flow):
        x = 0.9 + i * 3.15
        circle(s, x + 0.55, 1.3, 1.1, c, lab, 18 if len(lab) < 4 else 14)
        text(s, x - 0.2, 2.5, 2.6, 0.4, t, size=18, bold=True, color=NAVY, align=PP_ALIGN.CENTER)
        text(s, x - 0.2, 2.9, 2.6, 0.4, b, size=13, color=MUTED, align=PP_ALIGN.CENTER)
        if i < 3:
            arrow(s, x + 1.8, 1.85, x + 3.55, 1.85, width=2.5)
    box(s, 0.45, 3.55, 6.1, 3.3, *T_GREY)
    text(s, 0.75, 3.7, 5.6, 0.4, "The risk check, every frame", size=18, bold=True, color=NAVY)
    text(s, 0.75, 4.2, 5.6, 0.5, "d_stop = v \u00b7 t_r + v\u00b2 / (2 \u00b7 a_eff)", size=20, bold=True, color=TEAL)
    text(s, 0.75, 4.75, 5.6, 0.5, "margin = distance \u2212 d_stop \u2212 buffer \u2212 uncertainty", size=15,
         bold=True, color=TEAL)
    bullets(s, 0.75, 5.35, 5.6, 1.5, [("Negative margin ", "+ pedestrian present \u2192 HIGH risk"),
                                      ("Example from the log: ", "45 km/h, 38.2 m away, stopping 36.7 m, "
                                                                 "margin \u22125.3 m \u2192 warn")], size=13, gap=4)
    box(s, 6.75, 3.55, 6.13, 3.3, *T_TEAL)
    text(s, 7.05, 3.7, 5.6, 0.4, "Pedestrian state machine", size=18, bold=True, color=NAVY)
    states = [("WAITING", AMBER), ("ENTERING", RGBColor(0xE0, 0x6A, 0x00)), ("CROSSING", RED), ("EXITING", BLUE),
              ("CLEAR", RGBColor(0x3F, 0x8F, 0x3A)), ("UNKNOWN", PURPLE)]
    for i, (st, c) in enumerate(states):
        r, cc = divmod(i, 3)
        b = box(s, 7.05 + cc * 1.9, 4.25 + r * 0.6, 1.75, 0.45, c, radius=0.22)
        tf = b.text_frame
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        _run(p, st, 12, True, WHITE)
    bullets(s, 7.05, 5.55, 5.6, 1.3, ["Zones + temporal confirmation stop one-frame flicker.",
                                      "Warning escalates after N frames; clears only after a hold."], size=13, gap=4)
    return s


def s_roadmap(prs, num):
    s = new_slide(prs, "FEASIBILITY AND ROADMAP", num,
                  foot="Prototype cost: \u20b90 beyond a laptop. Future tabletop sign ~\u20b9750\u20131,300; field pilot quoted per site.")
    phases = [("NOW", "Prototype", T_TEAL, ["Working software PoC + README", "Synthetic suite + one real clip",
                                            "On-screen virtual rider sign"]),
              ("NEXT", "Validation", T_GREY, ["Film a real Indian crossing (with permission)", "Label, test day / night / rain",
                                              "Radar-checked speed; larger model"]),
              ("PILOT", "One crossing", T_GREEN, ["Edge GPU box + outdoor LED sign", "Road-authority approval",
                                                  "Before/after near-miss study"]),
              ("SCALE", "Beyond one road", T_GREY, ["One config profile per crossing", "Roll out across city, district, or state",
                                                   "Central log ranks risky crossings"])]
    for i, (k, t, tint, items) in enumerate(phases):
        x = 0.45 + i * 3.15
        box(s, x, 1.15, 2.98, 3.6, *tint)
        text(s, x + 0.2, 1.3, 2.6, 0.3, k, size=12, bold=True, color=TEAL, align=PP_ALIGN.CENTER)
        text(s, x + 0.2, 1.62, 2.6, 0.45, t, size=19, bold=True, color=NAVY, align=PP_ALIGN.CENTER)
        bullets(s, x + 0.25, 2.25, 2.6, 2.4, items, size=14, gap=8)
        if i < 3:
            arrow(s, x + 3.0, 2.95, x + 3.13, 2.95, width=2.5)
    feas = [("Rough Cost", "\u20b90 software PoC; ~\u20b9750\u20131,300 future tabletop sign; pilot uses CCTV + edge box + LED."),
            ("Who Deploys", "Municipal traffic cell, traffic police, or campus safety team."),
            ("Scalability", "Same software scales from one crossing to a district or state network."),
            ("Support Needed", "Crossing filming & pilot approval, speed-gun validation, edge-GPU + LED sign.")]
    for i, (t, b) in enumerate(feas):
        r, c = divmod(i, 2)
        x, y = 0.45 + c * 6.25, 5.0 + r * 0.95
        box(s, x, y, 6.0, 0.82, WHITE, T_TEAL[1])
        text(s, x + 0.2, y, 5.6, 0.82, [[(t + ": ", {"bold": True, "color": TEAL}), (b, {})]], size=13,
             anchor=MSO_ANCHOR.MIDDLE)
    return s


def s_team(prs, num):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    s.background.fill.solid()
    s.background.fill.fore_color.rgb = NAVY
    text(s, 0.8, 0.7, 11, 0.9, "Team Code Clashers", size=44, bold=True, color=WHITE)
    text(s, 0.8, 1.6, 11, 0.5, "SafeCross AI \u00b7 " + THEME, size=18, color=RGBColor(0x9F, 0xD8, 0xD4))
    for i, name in enumerate(["Harsada K", "Srijith S"]):
        x = 0.8 + i * 6.0
        box(s, x, 2.45, 5.6, 1.65, RGBColor(0x22, 0x4A, 0x78), radius=0.15)
        text(s, x + 0.3, 2.45, 5.0, 1.65,
             [[(name, {"bold": True, "size": 24})],
              [("Team Code Clashers", {"size": 13, "color": RGBColor(0x9F, 0xD8, 0xD4)})],
              [("Skills: Computer Vision & Pipeline \u00b7 Risk Engine \u00b7 Dashboard & Validation", {"size": 13})]],
             color=WHITE, space_after=3, anchor=MSO_ANCHOR.MIDDLE)
    bullets(s, 0.8, 4.55, 11.7, 1.8, [("Proof of concept: ", "complete repository with README (Google Drive ZIP)"),
                                      ("Demo video: ", "https://drive.google.com/file/d/14CQ-BxfW59NYFhPmAvG81dL0YrHm47JE/view?usp=sharing"),
                                      ("Credits: ", "Ultralytics YOLOv8n (AGPL-3.0), OpenCV, Streamlit; real clip: "
                                                    "Pexels video 4834901")], size=14, gap=6, color=WHITE,
            label=RGBColor(0x9F, 0xD8, 0xD4))
    text(s, 0.8, 6.55, 11.5, 0.5, "Thank you. SafeCross AI is an advisory prototype, not a certified traffic signal.",
         size=14, color=RGBColor(0xC9, 0xD6, 0xE6))
    return s


# ---------------------------------------------------------------- build
def build(slides, out):
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(W), Inches(H)
    prs.core_properties.title = "SafeCross AI"
    prs.core_properties.author = "Team Code Clashers"
    for i, fn in enumerate(slides, 1):
        fn(prs, i)
    prs.save(out)
    print("wrote", out)


if __name__ == "__main__":
    build([s_title, s_problem, s_solution, s_tech, s_scenarios, s_innovation, s_evidence, s_feasibility, s_impact],
          OUT / "SafeCross_AI_Idea_Submission.pptx")
    build([s_pitch_title, s_novelty, s_problem, s_how, s_solution,
           lambda p, n: s_scenarios(
               p, n, "LIVE DEMO \u00b7 WORKING PoC",
               "Current stage: Working software PoC (laptop CPU). Screenshot from synthetic demo clip (ground-truth detections)."),
           s_evidence, s_impact, s_roadmap, s_team],
          OUT / "SafeCross_AI_Pitch_Deck.pptx")
