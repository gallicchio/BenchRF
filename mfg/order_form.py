"""What is selected at JLCPCB, line by line in the form's own order, and the two papers that go into the Gerber zip.

mfg/make_release.py writes it into FABRICATION_NOTES.txt and stops if tools/check_order_notes.py finds a fault: a line missing or out of the form's
order, or a remark longer than the box's 200 characters. (That file is a copy of ai-pcb-design/tools/order_form/: change it there first.)

    IMPEDANCE_TABLE.txt      "Impedance Control: +-10%" asks for it in the zip: without it the order waits for a question
    ASSEMBLY_REQUEST.txt     how the 24 edge jacks go on, and where rails and tabs may be; ASSEMBLY_REQUEST.png is its drawing. All that the
                             assembly remark has no room for

With the jacks by hand (the default of make_release.py) the request is that their footprints stay empty, and JACKS_BY_HAND.txt, for the person who
solders them, says what to buy and how they go on. It is not in the zip.

Sizes, counts and what stands past which edge come from the board file.
"""
import collections
import math
import os
import re
import sys
import textwrap

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bringup"))
import board_info as BI
import jack_test as JT
import launch_geom as LG
import place as PL
import rfplan as RP
import stack as ST
from sexp import parse, kids, kid, val

THICK = (1.45, 1.70)                    # mm, finished, at the edge, asked for when JLCPCB fits the jacks: their slot is 1.73 (gen/footprints.py)
USUAL = (0.9 * ST.THICKNESS, 1.1 * ST.THICKNESS)        # JLCPCB's own tolerance, +-10 %. A jack goes on that too, so nothing is asked when they go on by hand
RAIL, SPARE, PLAIN_GAP = 5.0, 1.0, 2.0  # mm: JLCPCB's tooling edge; free beyond a part that stands out; routed gap where nothing does
TABS_FROM_CORNER = 2.0
EDGES = {"left": "the left short edge", "right": "the right short edge", "top": "the top long edge", "bottom": "the bottom long edge"}


class Board:
    """The board file, asked for its outline, its controlled lines and the parts at its edges. mm from the outline's top left corner."""

    def __init__(self, by_hand=False):
        """by_hand: JLCPCB leaves the edge jacks off."""
        self.by_hand = by_hand
        doc = parse(open(BI.PCB, encoding="utf-8").read())[0]
        xy = lambda n: (float(val(n, 1)), float(val(n, 2)))             # noqa: E731
        edge = [xy(kid(g, k)) for t in ("gr_line", "gr_arc", "gr_rect") for g in kids(doc, t) if val(kid(g, "layer"), 1) == "Edge.Cuts"
                for k in ("start", "mid", "end") if kid(g, k)]
        x0, y0 = min(p[0] for p in edge), min(p[1] for p in edge)
        self.w, self.h = max(p[0] for p in edge) - x0, max(p[1] for p in edge) - y0
        assert (round(self.w, 3), round(self.h, 3)) == (RP.W, RP.H), (self.w, self.h)
        names, rf = {val(n, 1): val(n, 2) for n in kids(doc, "net")}, set(RP.by_net())
        self.lines = collections.defaultdict(lambda: [0.0, set()])      # (layer, width) -> length, nets
        for s in kids(doc, "segment"):
            net = names.get(val(kid(s, "net"), 1), val(kid(s, "net"), 1)).lstrip("/")
            if net in rf:
                q = self.lines[val(kid(s, "layer"), 1), float(val(kid(s, "width"), 1))]
                q[0] += math.dist(xy(kid(s, "start")), xy(kid(s, "end")))
                q[1].add(net)
        self.vias = collections.Counter((float(val(kid(v, "size"), 1)), float(val(kid(v, "drill"), 1))) for v in kids(doc, "via"))
        self.jacks = []
        self.bodies, self.yards = {}, {}                                # ref -> box of the part's body, of its courtyard
        self.lands = []                                                 # (ref, pad, top side?, box) of every pad
        for f in kids(doc, "footprint"):
            at = kid(f, "at")
            (X, Y), a = xy(at), math.radians(-float(val(at, 3)) if len(at) > 3 else 0)
            ref = next(val(p, 2) for p in kids(f, "property") if val(p, 1) == "Reference")
            if "SMA_EndLaunch" in val(f, 1):
                self.jacks.append(ref)
            for p in kids(f, "pad"):
                (x, y), pa = xy(kid(p, "at")), math.radians(float(val(kid(p, "at"), 3)) if len(kid(p, "at")) > 3 else 0)
                w, h = xy(kid(p, "size"))
                cx, cy = X + x * math.cos(a) - y * math.sin(a) - x0, Y + x * math.sin(a) + y * math.cos(a) - y0
                bw, bh = abs(w * math.cos(pa)) + abs(h * math.sin(pa)), abs(w * math.sin(pa)) + abs(h * math.cos(pa))
                on = {q[1] for q in kid(p, "layers")[1:]}
                self.lands += [(ref, val(p, 1), top, (cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2))
                               for top, cu in ((True, "F.Cu"), (False, "B.Cu")) if on & {cu, "*.Cu"}]
            for lay, keep in (("F.Fab", self.bodies), ("F.CrtYd", self.yards)):
                pts = [xy(q) for t in ("fp_line", "fp_rect", "fp_poly") for g in kids(f, t) if val(kid(g, "layer"), 1) == lay
                       for q in [kid(g, k) for k in ("start", "end") if kid(g, k)] + (kids(kid(g, "pts"), "xy") if kid(g, "pts") else [])]
                if pts:
                    xs = [X + x * math.cos(a) - y * math.sin(a) - x0 for x, y in pts]
                    ys = [Y + x * math.sin(a) + y * math.cos(a) - y0 for x, y in pts]
                    keep[ref] = (min(xs), min(ys), max(xs), max(ys))

    def past(self, box):
        """{edge: mm} by which a box stands out of the board."""
        d = {"left": -box[0], "top": -box[1], "right": box[2] - self.w, "bottom": box[3] - self.h}
        return {e: round(v, 2) for e, v in d.items() if v > 0.05}

    def beside_jacks(self, within=1.0):
        """{(is it the centre land?, part's letters): [(mm, part, jack), ...]} of the parts whose pads are this near to a jack's land, on its side."""
        out = collections.defaultdict(list)
        for j, pad, top, a in self.lands:
            if j in self.jacks:
                near = {}
                for r, _, side, b in self.lands:
                    if r not in self.jacks and side == top:
                        d = math.hypot(max(a[0] - b[2], b[0] - a[2], 0), max(a[1] - b[3], b[1] - a[3], 0))
                        if d < within:
                            near[r] = min(d, near.get(r, 9))
                for r, d in near.items():
                    out[pad == "1", re.match(r"\D+", r)[0]].append((round(d, 2), r, j))
        return {k: sorted(v) for k, v in out.items()}

    def standing_out(self, edge):
        """[(ref, mm)] of the parts that JLCPCB fits and whose bodies stand past this edge."""
        return [(r, self.past(b)[edge]) for r, b in sorted(self.bodies.items(), key=lambda t: natural(t[0]))
                if edge in self.past(b) and not (self.by_hand and r in self.jacks)]

    def gap(self, edge):
        """The routed gap that a rail along this edge needs."""
        return max([PLAIN_GAP] + [math.ceil((mm + SPARE) * 2 - 0.1) / 2 for _, mm in self.standing_out(edge)])

    def windows(self, edge):
        """[(from, to)] along a short edge where a tab may be: nothing within SPARE of the edge or past it, by the parts' courtyards."""
        shut = sorted((b[1] - SPARE, b[3] + SPARE) for b in self.yards.values()
                      if (b[0] < SPARE if edge == "left" else b[2] > self.w - SPARE))
        at, out = TABS_FROM_CORNER, []
        for a, b in shut + [(self.h - TABS_FROM_CORNER, self.h)]:
            if a - at >= 4.0:                                           # a tab is 4 mm wide or more
                out.append((round(at, 1), round(a, 1)))
            at = max(at, b)
        return out


def natural(ref):
    return [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", ref)]


def spans(refs):
    """J1, J2, J3, J5 -> 'J1-J3, J5'."""
    out = []
    for r in sorted(refs, key=natural):
        k, n = re.match(r"(\D+)(\d+)", r).groups()
        if out and out[-1][0] == k and out[-1][2] == int(n) - 1:
            out[-1][2] = int(n)
        else:
            out.append([k, int(n), int(n)])
    return ", ".join("%s%d" % (k, a) if a == b else "%s%d-%s%d" % (k, a, k, b) for k, a, b in out)


# ---- the two papers in the zip
def impedance_table(B):
    ref = {"F.Cu": "layer 2 (In1.Cu)", "B.Cu": "layer 5 (In4.Cu)"}
    rows = {k: v for k, v in B.lines.items() if k[1] == ST.LINE_W}
    assert {k[0] for k in rows} == set(ref), rows.keys()
    neck = sum(v[0] for k, v in B.lines.items() if k[1] != ST.LINE_W)
    L = ["%s rev %s: IMPEDANCE TABLE" % (BI.NAME, BI.REV), "",
         "Stack-up %s (%.4f mm). Impedance control +-10%%. All sizes in mm." % (BI.STACKUP, ST.THICKNESS), "",
         "%-16s %-36s %-7s %-20s %-18s %-8s %s" % ("layer", "kind", "width", "gap to ground beside", "reference", "target", "length")]
    for n, (lay, w) in enumerate(sorted(rows, key=lambda k: k[0] != "F.Cu")):
        L.append("%-16s %-36s %-7g %-20g %-18s %-8s %.0f, in %d nets" % (
            "%d (%s)" % ({"F.Cu": 1, "B.Cu": 6}[lay], lay), "single line, coplanar, ground below" if lay == "F.Cu" else "single line, coplanar, ground above",
            w, ST.LINE_GAP, ref[lay], "50 ohm", rows[lay, w][0], len(rows[lay, w][1])))
    L += ["", "Every %g mm line on layers 1 and 6 is one of these. No other line is controlled. (%.0f mm of the same nets are narrower," % (ST.LINE_W, neck),
          "where they enter a chip's pad: please leave those as drawn.)",
          "If your calculation asks for another width or gap, please ask before you change it: the lines were solved as drawn (%.1f ohm)." % ST.LINE_Z0]
    return "\n".join(L) + "\n"


def assembly_request(B, code):
    J = B.jacks
    out = {e: B.standing_out(e) for e in EDGES}
    most = max(mm for v in out.values() for _, mm in v)
    assert not out["right"] and {r for v in out.values() for r, _ in v} == (set() if B.by_hand else set(J)) | {"J51"}, out
    P = lambda t: textwrap.wrap(t, 118, subsequent_indent="   ")        # noqa: E731
    L = ["%s rev %s: ASSEMBLY REQUEST. The drawing is ASSEMBLY_REQUEST.png." % (BI.NAME, BI.REV), "",
         "The board is %g x %g mm. Positions are in mm from its top left corner, seen from the top, x to the right and y down." % (B.w, B.h), ""]
    L += P("1. RAILS on the two SHORT edges only, the left one and the right one, with your fiducials and tooling holes. The board has %d fiducials of its own on the top, at %s, "
           "and no tooling holes. " % (len(PL.FIDUCIALS), ", ".join("(%g, %g)" % (x + B.w / 2, y) for x, y in PL.FIDUCIALS))
           + ("No rail, frame, tab or V-cut on the two long edges: edge connectors will clamp them later, and a burr would keep them off." if B.by_hand else
              "No rail, frame or tab on the two long edges, where jacks stand out by %.1f mm." % most))
    for e in ("left", "right"):
        L += P("   - %s: routed gap of %g mm or more. Tabs only at y %s.%s" % (
            EDGES[e][0].upper() + EDGES[e][1:], B.gap(e), ", ".join("%g to %g" % w for w in B.windows(e)),
            " Past this edge stand: %s." % ", ".join("%s (%.1f mm)" % q for q in out[e]) if out[e] else " Nothing stands out here."))
    if B.by_hand:
        L += P("2. EMPTY FOOTPRINTS: %s. These %d edge connectors are not in the parts list, and we solder them ourselves. Please leave their pads "
               "bare, on both sides: no part, no solder. They carry no solder paste." % (spans(J), len(J)))
        L += P("3. J51, the USB-C socket: its four shell legs stand in plated slots that carry no solder paste, so the reflow does not solder them. "
               "Please solder them by hand: they are what holds the socket.")
        L += P("4. Please take the rails off before delivery.")
        return "\n".join(L) + "\n"
    L += P("2. JACKS: %s, LCSC %s, Amphenol RF 132322. %d end-launch SMA jacks: each clamps the board's edge, threaded end off the board." % (
        spans(J), code, len(J)))
    L += P("   - Please solder five joints on each: the centre pin and both ground legs on the top, both ground legs on the bottom. The lands "
           "carry no solder paste.")
    L += P("   - Beside one leg of each jack on the long edges stands an LED, 0.4 mm from the leg's land. Please keep solder off it.")
    L += P("   - The jack's slot is 1.73 mm: the finished board must be %.2f to %.2f mm thick at the edge." % THICK)
    L += P("3. J51, the USB-C socket: please solder its four shell legs by hand. Their plated slots carry no solder paste.")
    L += P("4. Please take the rails off before delivery.")
    return "\n".join(L) + "\n"


def drawing(B, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    J, gap = set(B.jacks), {e: B.gap(e) for e in ("left", "right")}
    fig, ax = plt.subplots(figsize=(15, 7.4))
    box = lambda b, **k: ax.add_patch(Rectangle((b[0], b[1]), b[2] - b[0], b[3] - b[1], **k))                   # noqa: E731
    box((0, 0, B.w, B.h), fc="#e4f0e4", ec="black", lw=1.6)
    rails = {"left": (-gap["left"] - RAIL, 0, -gap["left"], B.h), "right": (B.w + gap["right"], 0, B.w + gap["right"] + RAIL, B.h)}
    for e, r in rails.items():
        box(r, fc="#bcd0e8", ec="black", lw=1.2)
        ax.text((r[0] + r[2]) / 2, B.h / 2, "RAIL, 5 mm, with fiducials", rotation=90, ha="center", va="center", fontsize=9)
        for a, b in B.windows(e):
            box((-gap["left"], a, 0, b) if e == "left" else (B.w, a, B.w + gap["right"], b), fc="#f6e3a8", ec="#a08020", lw=0.8, hatch="//")
    for ref, b in B.bodies.items():
        if B.past(b):
            if ref in J and B.by_hand:                                  # only what lies on the board: bare lands
                b = (max(b[0], 0), max(b[1], 0), min(b[2], B.w), min(b[3], B.h))
                box(b, fc="white", ec="black", lw=0.8, ls="--")
                inside = b[0] == 0
            else:
                box(b, fc="#d9b36c" if ref in J else "#bbbbbb", ec="black", lw=0.8)
                inside = "left" in B.past(b)
            ax.text(b[2] + 1 if inside else (b[0] + b[2]) / 2, (b[1] + b[3]) / 2, ref, ha="left" if inside else "center", va="center", fontsize=8)
    for y, t in ((-14, "NO rail, frame or tab on this long edge"), (B.h + 14, "NO rail, frame or tab on this long edge")):
        ax.text(B.w / 2, y, t, ha="center", va="center", fontsize=12, color="#b00000", weight="bold")
    ax.annotate("", (-gap["left"], -4), (0, -4), arrowprops=dict(arrowstyle="<->"))
    ax.text(-gap["left"] / 2, -5, "%g mm" % gap["left"], ha="center", va="bottom", fontsize=9)
    ax.annotate("", (B.w, -4), (B.w + gap["right"], -4), arrowprops=dict(arrowstyle="<->"))
    ax.text(B.w + gap["right"] / 2, -5, "%g mm" % gap["right"], ha="center", va="bottom", fontsize=9)
    ax.text(B.w / 2, B.h / 2, "%s rev %s, top side, %g x %g mm\nhatched: the only places for tabs\n%s"
            % (BI.NAME, BI.REV, B.w, B.h, ("dashed: %d connector footprints that stay EMPTY" if B.by_hand else "%d SMA jacks: solder on the top AND on the bottom") % len(J)), ha="center", va="center", fontsize=12)
    ax.set_xlim(-22, B.w + 14)
    ax.set_ylim(B.h + 18, -18)
    ax.set_aspect("equal")
    ax.axis("off")
    fig.savefig(path, dpi=130, bbox_inches="tight")
    plt.close(fig)


# ---- the form
def remarks(B, fill):
    near = [r for r, _ in B.standing_out("left")]
    empty = ("Leave J1-J42 (24 SMA) EMPTY, no solder on their pads. Hand-solder the 4 shell legs of J51 (USB-C). Rails and tabs ONLY on the 2 SHORT edges, "
             "gap %g mm at %s. See ASSEMBLY_REQUEST in the Gerber zip." % (B.gap("left"), "/".join(near)))
    return ("Fill and cap ALL %d plated holes of 0.20 and 0.25 mm, those in the QFN pads too. Jack pads reach the board edge on purpose: trim 0.2 mm at most." % fill
            + ("" if B.by_hand else " Finished thickness at the edge %.2f-%.2f mm." % THICK),
            empty if B.by_hand else "%d SMA edge jacks: solder top AND bottom. Rails and tabs ONLY on the 2 SHORT edges, gap %g mm at %s; none on the long edges. "
            "See ASSEMBLY_REQUEST in the Gerber zip." % (len(B.jacks), B.gap("left"), "/".join(near)))


# LCSC code -> (what, moisture level, source). Of the other parts, those whose data sheet here names a level say 1 (PE42482, PE43711, SiT1602, AOTA-B201610)
MOIST = {"C52917434": ("WS2812B-2020-V6, the jacks' lights", "5a", "its data sheet, 2.2: 24 hours out of the bag, else 70 to 75 C for 24 hours")}


def bake(codes):
    """The row "Bake Components". codes: LCSC code -> how many a board. It said No until 2026-12-26, when BenchPower's session looked the level up."""
    wet = [(n,) + MOIST[c] for c, n in sorted(codes.items()) if c in MOIST]
    return ("Bake Components", "Yes" if wet else "No", "No" if wet else None,
            "about $8: %s, moisture level %s" % (" and ".join("%d %s" % w[:2] for w in wet), "/".join(w[2] for w in wet)) if wet else "")


def dry(text, codes):
    """The faults: a part that must be dried before the oven, and a form that does not ask for it."""
    said = (re.findall(r"Bake Components \.+ (\w+)", text) + ["nothing"])[0]
    return ["Bake Components says %s, and the %s are moisture level %s" % (said, MOIST[c][0], MOIST[c][1]) for c in codes if c in MOIST and said != "Yes"]


def form(B, boards, assembled, fill, codes):
    """[(section, [(field, value, the form's default or None where ours is the default, why)])]"""
    pcb, asm = remarks(B, fill)
    size = min(B.vias)                                                  # (land, hole) of the smallest via
    assert size == (0.35, 0.2), size
    count = lambda t: "%d of 200 characters: paste what stands between the quotes" % len(t)                    # noqa: E731
    no = lambda *f: [(x, "No", None, "") for x in f]                    # noqa: E731
    return [
        ("PCB", [
            ("Base Material", "FR-4", None, ""),
            ("Layers", "%d" % ST.N, "2", "in the row High Precision PCB"),
            ("Dimensions", "%g x %g mm" % (B.w, B.h), None, "read from the zip. Another size: stop"),
            ("PCB Qty", "%d" % boards, None if boards == 5 else "5", ""),
            ("Product Type", "Industrial/Consumer electronics", None, "")]),
        ("PCB Specifications", [
            ("Different Design", "1", None, ""),
            ("Delivery Format", "Single PCB", None, ""),
            ("PCB Thickness", "1.6mm", None, "no thicker: the edge jacks' slot is 1.73 mm"),
            ("PCB Color", "Green", None, ""),
            ("Silkscreen", "White", None, ""),
            ("Material Type", "FR4 TG155", None, "the form selects it by itself with the 0.2 mm vias"),
            ("Surface Finish", "ENIG", "OSP", ""),
            ("Gold Thickness", '1 U"', None, "")]),
        ("High-spec Options", [
            ("Outer Copper Weight", "1 oz", None, ""),
            ("Inner Copper Weight", "0.5 oz", None, ""),
            ("Specify Layer Sequence", "No", None, ""),
            ("Specify Stackup", "Yes", "No", ""),
            ("Layer Stackup", BI.STACKUP, "No requirement", ""),
            ("   then a Reminder: %.4f mm, not 1.6" % ST.THICKNESS, "Yes", "No", "the thinner board suits the jacks"),
            ("Impedance Control", "+-10%", "No requirement", "IMPEDANCE_TABLE.txt, which it asks for, is in the zip"),
            ("Impedance Test Report", "No", None, ""),
            ("Via Covering", "Epoxy Filled & Capped", None, "vias stand in pads; free on six layers"),
            ("Min via hole size/diameter", "0.2mm/(0.3/0.35mm)", "0.3mm/(0.4/0.45mm)", "ours are %g mm with a hole of %g mm" % size),
            ("Board Outline Tolerance", "+-0.2mm (Regular)", None, ""),
            ("Confirm Production file", "Yes", "No", ""),
            ("Mark on PCB", "Remove Mark", None, ""),
            ("Electrical Test", "Flying Probe Fully Test", None, "")]
            + no("Gold Fingers", "Castellated Holes", "Press-Fit Hole", "Edge Plating", "Blind Slots", "UL Marking", "Backdrill", "Humidity Indicator Card")
            + [("PCB Remark", '"%s"' % pcb, "empty", count(pcb))]),
        ("PCB Assembly", [
            ("PCB Assembly", "On", "Off", ""),
            ("PCBA Type", "Standard", "Economic", ""),
            ("Assembly Side", "Top Side", None, ""),
            ("PCBA Qty", "%d" % assembled, "%d" % boards, ""),
            ("Edge Rails/Fiducials", "Added by JLCPCB", None, "the form may then show %g x %g: rails on the LONG edges. The remark forbids it" % (B.w, B.h + 2 * RAIL)),
            ("Confirm Parts Placement", "Yes", "No", ""),
            ("Stencil Storage", "No", None, ""),
            ("Fixture Storage", "No", None, ""),
            ("Parts Selection", "By Customer (Self-Service)", None, "")]),
        ("Advanced Options, row by row, left then right", [
            bake(codes), ("Photo Confirmation", "No", None, ""),
            ("Board Cleaning", "No", None, ""), ("Conformal Coating", "No", None, ""),
            ("Packaging", "Antistatic bubble film", None, ""), ("Special stencil", "No", None, ""),
            ("Depanel boards & edge rail before delivery", "Yes", "No", ""), ("Solder Paste", "High temp.", None, ""),
            ("Flying Probe Test", "No", None, ""), ("Nitrogen reflow soldering", "No", None, ""),
            ("Function test", "No", None, ""), ("Assembly remark", '"%s"' % asm, "No", count(asm))]),
        ("Stencil", [("Stencil", "Off", None, "the assembly makes its own")]),
        ("NEXT: the page Bill of Materials", [
            ("BOM", BI.NAME + "_bom.csv", None, ""),
            ("CPL", BI.NAME + "_cpl_jlcpcb_upload.csv", None, "not the _kicad_native one")]),
    ]


def lines(B, boards, assembled, fill, codes):
    out = ["1. Upload %s_gerbers.zip with Add gerber file (or Re-Upload)." % BI.NAME,
           "2. Set the form from top to bottom. A line marked >> is NOT the form's default: it must be changed.", ""]
    for section, rows in form(B, boards, assembled, fill, codes):
        out.append("  " + section)
        for field, value, default, why in rows:
            say = " ".join(x for x in ("NOT %s." % default if default else "", why) if x)
            head = "  %s %s %s" % (">>" if default else "  ", field + " " + "." * (46 - len(field)), value)
            if len(value) > 60:                                         # a remark: alone on its line, the reason under it
                out += [head, " " * 53 + say]
            else:
                out.append((head.ljust(84) + " " + say).rstrip())
        out.append("")
    return out


# A part that sells out, and what may take its place on the same pads, turned alike: (its maker and number, what it costs the board)
# as the parts page showed it for BenchPower's order (its session, 2026-12-28); in JLCPCB's parts data its componentProductType is 2, here no other code's
UNTICKED = {"C52917434": "The processing of this component is difficult ... it will be reviewed"}
INSTEAD = {"C535146": ("C600804", "BORN BDFN2C181R", "about 1 dB of match and 0.1 dB of loss at 6 GHz, computed"),      # data sheets compared 2026-12-26: docs/DATASHEETS.md
           "C5128505": ("C5765982", "JWT CF4012M00010", "margin: at worst the crystal asks for 1.7 times as much of the chip to start, computed")}      # 2026-12-27


def after(B, smt, by, assembled, paddle):
    """The pages behind the form, and when to stop."""
    J, W = B.jacks, lambda t: textwrap.wrap(t, 130, subsequent_indent="   ")                                 # noqa: E731
    n = collections.Counter(r["lcsc"] for r in smt)
    sw = next(r["lcsc"] for r in smt if "QFN-24" in r["fp"])
    t = W("3. The parts page must say %d parts detected, all confirmed, no shortage. Quantities for %d boards: %s (the switch) %d, %s." % (
        len(by), assembled, sw, n[sw] * assembled,
        "and no SMA jack" if B.by_hand else "%s (the jack) %d" % (next(r["lcsc"] for r in smt if r["ref"] == J[0]), len(J) * assembled)))
    for c in sorted(set(UNTICKED) & set(n)):
        t += W("   %s (%s, %d a board) comes up there without its tick, \"%s\": tick it, or it is left off. The box at the "
               "top may then still show a dash, and the page count one part more confirmed than detected: no fault, if every row has its tick and the quote page says %d items." % (
                   c, next(r["value"] for r in smt if r["lcsc"] == c), n[c], UNTICKED[c], len(by)))
    for c in sorted(set(INSTEAD) & set(n)):
        t += W("   If that page is short of %s (%s): choose %s (%s) in its line. It fits the same pads and costs %s." % (c, next(r["value"] for r in smt if r["lcsc"] == c), *INSTEAD[c]))
    t += W("4. The page Component Placements: hold every part in PLACEMENT_CHECKS.txt against the preview. L1 is placed by its dot, not by its pad "
           "numbers: the dot belongs at its 1.1 V end, by the silkscreen's dot. Stop if a part stands off its pads or anything is turned. "
           "A black and white checkerboard is a part without a drawing at JLCPCB, not a fault.")
    t += W("5. The production file, before confirming it. Stop unless: the %d holes in the centre pads of the QFN-24s are among the filled ones (the drill file "
           "calls them component holes, and solder paste is printed onto them); rails and tabs are on the short edges only and stand clear of %s, as in ASSEMBLY_REQUEST.png; the lines on the top and the bottom are still %g mm wide." % (paddle, "J51 and of the jacks' bare pads" if B.by_hand else "the jacks", ST.LINE_W))
    return t + [""]


def jacks_by_hand(B, assembled):
    """For the person who buys and solders the jacks. Sizes: Amphenol's drawing 132322, rev D, and gen/launch_geom.py. Heat and order of work: judgement."""
    P = lambda t: textwrap.wrap(t, 118, subsequent_indent="   ")        # noqa: E731
    n, alone = len(B.jacks), 14
    near = B.beside_jacks()
    least = lambda centre, kind: near[centre, kind][0][0]               # noqa: E731
    trig = [r for _, r, _ in near[False, "D"] if r in ("D41", "D42")]
    assert trig == ["D41", "D42"] and near[True, "C"][-1][0] < 1 and ("R904", "J42") in [x[1:] for x in near[True, "R"]], near
    L = ["%s rev %s: THE %d SMA JACKS OF A BOARD, BOUGHT AND SOLDERED BY HAND" % (BI.NAME, BI.REV, n), "", "BUY"]
    L += P("- Amphenol RF 132322: SMA end-launch jack, 0.250 inch square flange, for a 0.062 inch board, gold on brass. The number is complete as it stands. "
           "Nothing else fits for certain: the pads and the launch under them were solved for this one.")
    L += P("- %d for %d boards, and %d more for accidents: %d." % (n * assembled, assembled, 4, n * assembled + 4))
    L += P("- A board used alone needs %d of its %d: J1-J8 (B1 to B8), J11-J14 (I1 to I4), J41 and J42 (the triggers). J21-J28 chain a second board, J31 and "
           "J32 are AUX; they can follow later: `*TST?` passes without them (simulated). That is %d for %d boards, and 3 more: %d." % (alone, n, alone * assembled, assembled, alone * assembled + 3))
    L += ["", "BEFORE THE FIRST ONE"]
    L += P("- Bring the board up first (PLAN.md, 'The first tests on a real board', 1 to 3). A board that does not start needs no jacks yet.")
    L += P("- Before the first USB cable: are the four shell legs of J51 soldered? Their slots carry no paste, and the order asks JLCPCB to do them by hand. If they are "
           "bare, solder them, or the first pull at the cable lifts the socket's sixteen small pads.")
    L += P("- Do the first one on a board that JLCPCB has not assembled: does it go on, and how much heat does it want? The jack's slot is 1.73 mm, by the drawing's "
           "general tolerance 1.53 to 1.93, and the board %.2f to %.2f by JLCPCB's. It should slide on without force. If it does not, look for a burr on the edge, try "
           "another jack, and write down both thicknesses: do not press it on." % USUAL)
    L += ["", "EACH JACK: five joints"]
    L += P("1. USB unplugged. Push the jack on until its flange stands flat against the board's edge, the pin in the middle of the centre pad. A gap there is a "
           "longer ground path and costs match at 6 GHz.")
    L += P("2. Tack one ground leg on the top. Look again: flush, square, the pin on its pad. Then the second leg on the top and both on the bottom.")
    L += P("3. The ground pads run straight into the planes, without spokes, so they draw much heat: a broad tip, 350 to 380 C (an estimate), flux, and better "
           "still a board warmed from below to 100 C. Solder must flow along the leg and wet the pad, not sit on it as a ball.")
    L += P("4. The centre pin last, with little solder: a thin fillet along the pin. A blob there is capacitance, and the gap to the ground beside it is %.2f mm." % LG.GAP_PAD)
    L += P("5. Small parts stand close to the jacks' pads, and a broad tip moves them. Keep the tip on the outer 3 mm of each pad, towards the board's edge. Behind the "
           "centre pad: the blocking capacitor (C1201 to C1232) at %.2f mm, at B1 to B8 and I1 to I4 a resistor of the DC tap (R8011 to R8141) at %.2f, and R904 at "
           "J42. Beside the ground pads: an LED at %.2f mm on the long edges, and at the trigger jacks D41 and D42 at %.2f. Look at these parts under the "
           "magnifier after each jack." % (least(True, "C"), least(True, "R"), least(False, "D"), next(d for d, r, _ in near[False, "D"] if r in trig)))
    L += ["", "AFTER"]
    L += P("- All five joints whole under a magnifier. With an ohmmeter and USB unplugged, no short from the centre contact to the shell at any jack.")
    L += P("- Nothing plugged in: `:MEASure:VOLTage:ZERO`, then `*TST?`: 0 failures. Every empty jack B1 to B8 and I1 to I4 reads about 1.25 V, OPEN.")
    L += P("- THAT DOES NOT PROVE THE CENTRE JOINTS. A pin that does not touch its pad reads 1.25 V too, and `*TST?` passes (simulated). For B1 to B8 and I1 to I4: "
           "`python3 bringup/jack_test.py`, and screw a short or a 50 ohm load on one jack after another. It says which jack falls to 0 V and whether it stays there "
           "while you push the plug from side to side. By hand: `:MEASure:VOLTage? B1`, and so on.")
    L += P("- The other jacks have no DC tap: an ohmmeter from the centre contact, inside the jack, to the pad behind it, under 1 ohm.")
    L += ["  " + x for x in JT.by_ohmmeter()]
    L += P("- A blocking capacitor that has come off shows in none of these. The first sweep of every route does (PLAN.md, test 5).")
    L += ["", "WHENEVER A CABLE GOES ON OR COMES OFF: TWO WRENCHES"]
    L += P("- Hold the jack's square flange (6.35 mm, 1.65 mm thick) with a thin 1/4 inch wrench while the nut is turned with the other, 0.56 N m at most. The nut turns about an "
           "axis that lies in the board's plane, so with nothing held against it the board itself is bent: about 1000 microstrain beside the jack (an estimate; 30 mm "
           "of board helping), which is where ceramic capacitors begin to crack, and the blocking capacitor stands less than 1 mm behind the pad. The case does not "
           "hold the flange: it has 0.3 mm of play all round, which is 5 degrees.")
    return "\n".join(L) + "\n"
