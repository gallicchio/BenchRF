"""The silkscreen: what the board says about itself. Called by gen/board.py. The class is GPiBridge's (gen/silk.py).

Top: every jack's name beside it, large; each RF chip's name in the plan (P1, E1, T1, X1, M1: gen/rfplan.py); what each
other chip is; the designators of chips and crystals; the buttons, the test points and the debug connector's pins; the
name, revision, date, limits and licences. Bottom: every jack's name again, and the standoffs' note.

Placement is checked as it is made: no text over a pad, a via, a hole, another text or a part's body, nothing within
0.2 mm of the edge. A label that cannot be placed is reported, never forced. JLCPCB prints nothing finer than 0.15 mm lines
and nothing legible under 0.8 mm: both are the least here.
"""
import math

import pcbnew

import board_info as BI
import circuit as CI
import place as PL
import rfplan as RP

STROKE = 0.15
TEXT_H = 0.8
REF_W = 0.7
EDGE = 0.2
PAD_GAP = 0.15
GAP = 0.12
PASSIVE_FOOTPRINTS = ("R_0402", "C_0402", "R_0603", "C_0603", "R_0805", "R_Array", "Infineon_TSLP", "Nexperia_DSN", "LED_WS2812B-2020")


def ref_sides(ref):
    """Which side of its part a designator may stand on; the passives' are on the fab layer only."""
    if ref[0] in "UYL" and ref not in CI.NAME_OF:
        return "UDRL"
    return "fab"


def mm(v):
    return pcbnew.FromMM(float(v))


INK = (((-2.42, -3.16), (2.42, -2.2)), ((-2.64, -3.16), (2.64, -2.98)))      # mm, two corners each: see ink_under_shell. The second reaches past the pegs


class Silk:
    def __init__(self, board, P, B):
        self.board, self.P, self.B = board, P, B
        self.W, self.H = RP.W, RP.H
        self.blocked = {pcbnew.F_SilkS: [], pcbnew.B_SilkS: []}    # (x0, y0, x1, y1, what)
        self.placed = {pcbnew.F_SilkS: [], pcbnew.B_SilkS: []}
        self.problems = []

    # ---- geometry --------------------------------------------------------------
    def box(self, bb, grow=0.0):
        x0, y0 = self.B(pcbnew.VECTOR2I(bb.GetX(), bb.GetY()))
        x1, y1 = self.B(pcbnew.VECTOR2I(bb.GetRight(), bb.GetBottom()))
        return (x0 - grow, y0 - grow, x1 + grow, y1 + grow)

    @staticmethod
    def hit(a, b):
        return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]

    def free(self, layer, r):
        """Why the rectangle r cannot take silkscreen on `layer`, or None."""
        if r[0] < -self.W / 2 + EDGE or r[1] < EDGE or r[2] > self.W / 2 - EDGE or r[3] > self.H - EDGE:
            return "the board edge"
        for b in self.blocked[layer] + self.placed[layer]:
            if self.hit(r, b):
                return b[4]
        return None

    def obstacles(self, fps):
        """Pads, vias, holes and part bodies, on the side each is seen from."""
        top, bot = pcbnew.F_SilkS, pcbnew.B_SilkS
        for fp in fps.values():
            ref = fp.GetReference()
            back = fp.GetLayer() == pcbnew.B_Cu
            for pad in fp.Pads():
                r = self.box(pad.GetBoundingBox(), PAD_GAP)
                tht = pad.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH)
                if tht or pad.IsOnLayer(pcbnew.F_Cu):
                    self.blocked[top].append(r + ("%s pad %s" % (ref, pad.GetNumber()),))
                if tht or pad.IsOnLayer(pcbnew.B_Cu):   # (an end-launch jack has ground pads there too)
                    self.blocked[bot].append(r + ("%s pad %s" % (ref, pad.GetNumber()),))
            # the body: its fab outline (what sits on the board), else the courtyard
            fab = [it for it in fp.GraphicalItems() if it.GetLayer() in (pcbnew.F_Fab, pcbnew.B_Fab)
                   and it.GetClass() == "PCB_SHAPE"]
            if not fab:                                    # a test point: its pad and ring
                fab = [it for it in fp.GraphicalItems() if it.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS)]
                fab += list(fp.Pads())
            if not fab:
                continue
            bb = fab[0].GetBoundingBox()
            for it in fab[1:]:
                bb.Merge(it.GetBoundingBox())
            body = self.box(bb)
            if ref.startswith("H"):
                continue                                   # its hole is a pad above
            self.blocked[bot if back else top].append(body + ("%s body" % ref,))
        for x, y in PL.FIDUCIALS:
            r = PL.FID_KEEP / 2
            self.blocked[top].append((x - r, y - r, x + r, y + r, "a fiducial"))
        for t in self.board.GetTracks():
            if t.Type() == pcbnew.PCB_VIA_T:
                r = self.box(t.GetBoundingBox(), 0.05)
                self.blocked[top].append(r + ("via",))
                self.blocked[bot].append(r + ("via",))

    def keep_graphics(self, fps):
        """Footprints' own silkscreen: passives' dashes dropped, the rest
        widened to 0.15 mm and counted as placed."""
        for fp in fps.values():
            name = fp.GetFPIDAsString().split(":")[-1]
            for it in list(fp.GraphicalItems()):
                if it.GetLayer() not in (pcbnew.F_SilkS, pcbnew.B_SilkS):
                    continue
                bb = self.box(it.GetBoundingBox())
                if bb[0] < -self.W / 2 + EDGE or bb[2] > self.W / 2 - EDGE or bb[1] < EDGE or bb[3] > self.H - EDGE:
                    fp.Remove(it)                       # a connector's outline where it hangs over the edge
                    continue
                if it.GetClass() == "PCB_TEXT":
                    t = it
                    t.SetTextThickness(mm(STROKE))
                    self.placed[it.GetLayer()].append(self.box(t.GetBoundingBox(), GAP) + ("%s text" % fp.GetReference(),))
                    continue
                if name.startswith(PASSIVE_FOOTPRINTS):
                    fp.Remove(it)
                    continue
                if not it.IsSolidFill() and pcbnew.ToMM(it.GetWidth()) < STROKE:
                    it.SetWidth(mm(STROKE))
                self.placed[it.GetLayer()].append(self.box(it.GetBoundingBox(), GAP) + ("%s outline" % fp.GetReference(),))

    # ---- texts -------------------------------------------------------------------
    def _style(self, t, h, w=None, stroke=STROKE, bottom=False, angle=0):
        t.SetBold(False)                 # first: un-bolding resets the stroke to size/8
        t.SetItalic(False)
        t.SetTextSize(pcbnew.VECTOR2I(mm(w or h), mm(h)))
        t.SetTextThickness(mm(stroke))
        t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_CENTER)
        t.SetVertJustify(pcbnew.GR_TEXT_V_ALIGN_CENTER)
        t.SetMirrored(bottom)
        t.SetTextAngleDegrees(angle)

    def _extent(self, t):
        return self.box(t.GetEffectiveTextShape().BBox())

    def label(self, text, x, y, h=TEXT_H, w=None, stroke=STROKE, bottom=False, angle=0, justify="center",
              what=None):
        """A board text centred (or left/right justified) at (x, y); placed
        only where it is free."""
        layer = pcbnew.B_SilkS if bottom else pcbnew.F_SilkS
        t = pcbnew.PCB_TEXT(self.board)
        t.SetText(text)
        t.SetLayer(layer)
        self._style(t, h, w, stroke, bottom, angle)
        if justify != "center":
            t.SetHorizJustify({"left": pcbnew.GR_TEXT_H_ALIGN_LEFT, "right": pcbnew.GR_TEXT_H_ALIGN_RIGHT}[justify])
        t.SetPosition(self.P(x, y))
        r = self._extent(t)
        why = self.free(layer, r)
        if why:
            self.problems.append("label %r at (%.2f, %.2f), extent (%.2f, %.2f)-(%.2f, %.2f): over %s"
                                 % ((text, x, y) + tuple(r) + (why,)))
            return None
        self.board.Add(t)
        self.placed[layer].append((r[0] - GAP, r[1] - GAP, r[2] + GAP, r[3] + GAP, "label %r" % text))
        return r

    def label_any(self, text, spots, **kw):
        """The first of `spots` ((x, y) or (x, y, angle)) where `text` fits; if none
        does, the problem is reported for the first."""
        n = len(self.problems)
        for k, s in enumerate(spots):
            x, y = s[0], s[1]
            a = dict(kw, angle=s[2]) if len(s) > 2 else kw
            r = self.label(text, x, y, **a)
            if r is not None:
                del self.problems[n:]
                return r
        del self.problems[n + 1:]
        return None

    def dot(self, x, y, r=0.2, bottom=False):
        """A filled dot: pin 1.  Returns why it cannot go at (x, y), or None once placed."""
        layer = pcbnew.B_SilkS if bottom else pcbnew.F_SilkS
        box = (x - r, y - r, x + r, y + r)
        why = self.free(layer, box)
        if why:
            return "(%.2f, %.2f): %s" % (x, y, why)
        s = pcbnew.PCB_SHAPE(self.board)
        s.SetShape(pcbnew.SHAPE_T_CIRCLE)
        s.SetCenter(self.P(x, y))
        s.SetEnd(self.P(x + r, y))
        s.SetFilled(True)
        s.SetLayer(layer)
        s.SetWidth(mm(0.05))
        self.board.Add(s)
        self.placed[layer].append((x - r - GAP, y - r - GAP, x + r + GAP, y + r + GAP, "dot"))
        return None

    def line(self, pts, bottom=False, width=STROKE):
        layer = pcbnew.B_SilkS if bottom else pcbnew.F_SilkS
        for a, b in zip(pts, pts[1:]):
            s = pcbnew.PCB_SHAPE(self.board)
            s.SetShape(pcbnew.SHAPE_T_SEGMENT)
            s.SetStart(self.P(*a)); s.SetEnd(self.P(*b))
            s.SetLayer(layer); s.SetWidth(mm(width))
            r = self.box(s.GetBoundingBox())
            why = self.free(layer, r)
            if why:
                self.problems.append("line (%.2f, %.2f)-(%.2f, %.2f): over %s" % (a[0], a[1], b[0], b[1], why))
                continue
            self.board.Add(s)
            self.placed[layer].append((r[0] - GAP, r[1] - GAP, r[2] + GAP, r[3] + GAP, "line"))

    # ---- designators ---------------------------------------------------------------
    def ink_under_shell(self, fps):
        """The USB socket's grounded steel shell lies on the mask, and under its front edge run 5 V (its two pairs of pins joined) and a USB line.
        Mask is paint: a patch of ink is a second layer. In the socket's own frame, between the pads' openings and the two pegs."""
        fp = fps["J51"]
        a = math.radians(fp.GetOrientationDegrees())
        cx, cy = self.B(fp.GetPosition())
        for box in INK:
            c = [(cx + x * math.cos(a) + y * math.sin(a), cy - x * math.sin(a) + y * math.cos(a)) for x, y in box]
            s = pcbnew.PCB_SHAPE(self.board)
            s.SetShape(pcbnew.SHAPE_T_RECT)
            s.SetLayer(pcbnew.F_SilkS)
            s.SetFilled(True)
            s.SetWidth(0)
            s.SetStart(self.P(*c[0]))
            s.SetEnd(self.P(*c[1]))
            self.board.Add(s)

    def references(self, fps):
        top = pcbnew.F_SilkS
        bodies = {}
        for ref, fp in fps.items():
            if fp.GetLayer() == pcbnew.B_Cu:
                continue
            bb = None
            for pad in fp.Pads():
                pb = pad.GetBoundingBox()
                if bb is None:
                    bb = pb
                else:
                    bb.Merge(pb)
            for it in fp.GraphicalItems():
                if it.GetLayer() == pcbnew.F_Fab and it.GetClass() == "PCB_SHAPE":
                    bb.Merge(it.GetBoundingBox()) if bb is not None else None
            bodies[ref] = self.box(bb) if bb is not None else None
        for ref in sorted(fps, key=_refkey):
            fp = fps[ref]
            t = fp.Reference()
            sides = ref_sides(ref)
            if fp.GetLayer() == pcbnew.B_Cu or sides == "fab" or bodies.get(ref) is None:
                self._to_fab(fp)
                continue
            self._style(t, TEXT_H, REF_W)
            x0, y0, x1, y1 = bodies[ref]
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            done = False
            for gap in (0.2, 0.45):
                for side in sides:
                    for angle in ((0,) if side in "UD" else (0, 90)):
                        t.SetTextAngleDegrees(angle)
                        t.SetPosition(self.P(cx, cy))
                        ex = self._extent(t)
                        hw, hh = (ex[2] - ex[0]) / 2, (ex[3] - ex[1]) / 2
                        x, y = {"U": (cx, y0 - gap - hh), "D": (cx, y1 + gap + hh),
                                "L": (x0 - gap - hw, cy), "R": (x1 + gap + hw, cy)}[side]
                        t.SetPosition(self.P(x, y))
                        r = self._extent(t)
                        if self.free(top, r) or not self._nearest_is(ref, r, bodies):
                            continue
                        self.placed[top].append((r[0] - GAP, r[1] - GAP, r[2] + GAP, r[3] + GAP, "%s ref" % ref))
                        t.SetLayer(top)
                        t.SetVisible(True)
                        done = True
                        break
                    if done:
                        break
                if done:
                    break
            if not done:
                self._to_fab(fp)

    @staticmethod
    def _nearest_is(ref, r, bodies):
        """The label's nearest part body is its own: never ambiguous."""
        cx, cy = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2

        def dist(b):
            dx = max(b[0] - cx, 0, cx - b[2])
            dy = max(b[1] - cy, 0, cy - b[3])
            return math.hypot(dx, dy)
        mine = dist(bodies[ref])
        return all(dist(b) > mine + 0.05 for k, b in bodies.items() if k != ref and b is not None)

    def _to_fab(self, fp):
        """The designator on the fab layer only, for the assembly drawing.  Most
        footprints already draw it there (a ${REFERENCE} text sized to the
        part); then the field itself is hidden, or the drawing shows it twice."""
        t = fp.Reference()
        back = fp.GetLayer() == pcbnew.B_Cu
        t.SetLayer(pcbnew.B_Fab if back else pcbnew.F_Fab)
        own = any(it.GetClass() == "PCB_TEXT" and "${REFERENCE}" in it.GetText()
                  and it.GetLayer() in (pcbnew.F_Fab, pcbnew.B_Fab) for it in fp.GraphicalItems())
        if own:
            t.SetVisible(False)
            self._fab_text(fp)
            return
        self._style(t, 0.5, 0.5, 0.08, bottom=back)
        t.SetPosition(fp.GetPosition())
        t.SetVisible(True)


    def _fab_text(self, fp):
        """The footprint's own fab designator, legible in the assembly drawing
        and inside the part: Raspberry Pi's are drawn with a 0.01 mm hairline,
        and the test points' and the button's sit outside them, on top of the
        silkscreen labels."""
        body = None
        for it in list(fp.GraphicalItems()) + list(fp.Pads()):
            if it.GetClass() == "PCB_TEXT" or (it.GetClass() == "PCB_SHAPE" and it.GetLayer() not in (pcbnew.F_Fab, pcbnew.B_Fab)):
                continue
            bb = it.GetBoundingBox()
            if body is None:
                body = bb
            else:
                body.Merge(bb)
        x0, y0, x1, y1 = self.box(body)
        side = min(x1 - x0, y1 - y0)
        for it in fp.GraphicalItems():
            if it.GetClass() == "PCB_TEXT" and "${REFERENCE}" in it.GetText() and it.GetLayer() in (pcbnew.F_Fab, pcbnew.B_Fab):
                h = max(0.25, min(1.0, 0.45 * side))
                it.SetTextSize(pcbnew.VECTOR2I(mm(h), mm(h)))
                it.SetTextThickness(mm(max(0.04, 0.15 * h)))
                it.SetPosition(fp.GetPosition())
                if fp.GetReference() in {}:
                    dx, dy = {}[fp.GetReference()]
                    it.SetPosition(fp.GetPosition() + pcbnew.VECTOR2I(mm(dx), mm(dy)))
                it.SetKeepUpright(True)          # Raspberry Pi's parts are turned 180 with U1


def _refkey(ref):
    """Big parts first (they have the fewest places), then by letter and number."""
    order = {"U": 0, "Q": 1, "Y": 2, "L": 3, "J": 4, "D": 5, "R": 6, "C": 7}
    letters = "".join(c for c in ref if c.isalpha())
    num = int("".join(c for c in ref if c.isdigit()) or 0)
    return (order.get(letters, 9), letters, num)


# ---------------------------------------------------------------------------

AROUND = [(0, -1), (0, 1), (-1, 0), (1, 0), (-1, -1), (1, -1), (-1, 1), (1, 1)]


def around(S, text, x, y, hx, hy, h=TEXT_H, w=None, **kw):
    """Beside a part whose half size is hx by hy, wherever there is room, nearest first."""
    n = 0.9 * (w or h) * len(text) / 2
    spots = []
    for d in (0.25, 0.4, 0.6, 0.8, 1.0, 1.25, 1.5, 1.8, 2.1, 2.5):
        for sx, sy in AROUND:
            spots.append((x + sx * (hx + d + n), y + sy * (hy + d + h / 2)) if sx and not sy else (x + sx * hx * 0.7, y + sy * (hy + d + h / 2)))
    grid = [(math.hypot(dx, dy), dx, dy) for dx in [0.25 * k for k in range(-24, 25)] for dy in [0.25 * k for k in range(-20, 21)]
            if math.hypot(max(0, abs(dx) - hx - n), max(0, abs(dy) - hy - h / 2)) < 2.6]
    spots += [(x + dx, y + dy) for _, dx, dy in sorted(grid)]
    return S.label_any(text, spots, h=h, w=w, **kw)


BLOCK_X = 78.5                                          # who, what, when: the north-east corner
BLOCK = [(BI.TITLE, 6.6, 3.0)]
for _k, (_t, _h) in enumerate((("4 instruments to 8 board ports, 10 MHz to 6 GHz", 0.9), ("by " + BI.AUTHORS, 0.9), (BI.URL, 0.9),
                               ("rev %s  %s" % (BI.REV, BI.DATE), 0.8), ("CERN-OHL-P-2.0 hardware, MIT firmware", 0.8),
                               *((t, 1.0) for t in BI.LIMITS))):
    BLOCK.append((_t, 10.2 + 1.7 * _k + 0.5 * (_k > 1) + 0.5 * (_k > 4), _h))      # two wider gaps, for the ground's vias


def reserved():
    """Where the largest texts go: gen/copper.py puts no ground via there."""
    out = []
    for t, y, h in BLOCK:
        w = 0.5 * len(t) * h * (0.8 if len(t) > 40 else 1.0) + 0.6
        out.append((BLOCK_X - w, y - h * 0.7, BLOCK_X + w, y + h * 0.9))
    for name in CI.JACK:
        north = name[0] == "B"
        x = (RP.PORT_X[int(name[1:])] if north else RP.SOUTH_X[name]) - 5.1
        a, b = (1.5, 1.05) if len(name) < 3 else (0.85, 2.2)
        y = 2.4 if north else RP.H - 2.4
        out.append((x - a, y - b, x + a, y + b))
    return out


def between_lines(x, y):
    """Whether a ground via at (x, y) in the title block stands between two lines of print. True outside the block."""
    for t, ty, h in BLOCK:
        w = 0.5 * len(t) * h * (0.8 if len(t) > 40 else 1.0) + 0.6
        if abs(x - BLOCK_X) < w + 0.3 and -0.65 * h - 0.3 < y - ty < 0.86 * h + 0.3:      # the letters' own height, and the via's half
            return False
    return True


WHAT = {"U1": "RP2354A", "U2": "3.3 V logic", "U3": "3.3 V RF", "U4": "3.3 V synth", "U5": "trigger", "U61": "ATT 1",
        "U62": "ATT 2", "U63": "meter AD8317", "U64": "refl", "U65": "MAX2871", "U91": "ADC B",
        "U92": "ADC I", "U93": "TMP117", "U96": "buffer", "U97": "buffer", "U98": "buffer", "U94": "calibration flash", "Y2": "25 MHz", "Y1": "12 MHz"}


def apply(board, fps, P, B):
    S = Silk(board, P, B)
    S.obstacles(fps)
    S.keep_graphics(fps)
    S.ink_under_shell(fps)
    labels(S, fps, B)
    S.references(fps)
    for msg in S.problems:
        print("   SILK: " + msg)
    n_top = sum(1 for fp in fps.values() if fp.Reference().GetLayer() == pcbnew.F_SilkS)
    print("silk: %d labels, %d of %d designators on the silkscreen (the rest on the fab layer), %d problems"
          % (len(S.placed[pcbnew.F_SilkS]) + len(S.placed[pcbnew.B_SilkS]), n_top, len(fps), len(S.problems)))
    return S


def size(fps, ref, S):
    bb = None
    for it in list(fps[ref].Pads()) + [g for g in fps[ref].GraphicalItems() if g.GetLayer() == pcbnew.F_Fab and g.GetClass() == "PCB_SHAPE"]:
        r = S.box(it.GetBoundingBox())
        bb = r if bb is None else (min(bb[0], r[0]), min(bb[1], r[1]), max(bb[2], r[2]), max(bb[3], r[3]))
    return (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2, (bb[2] - bb[0]) / 2, (bb[3] - bb[1]) / 2


def labels(S, fps, B):
    H = RP.H
    for name in CI.JACK:                                # the jacks: the largest text on the board, west of each
        north = name[0] == "B"
        x = RP.PORT_X[int(name[1:])] if north else RP.SOUTH_X[name]
        h = 1.5 if len(name) == 2 else 1.2
        Y = (lambda d: d) if north else (lambda d: H - d)
        spots = [(x - 5.1 + dx, Y(d), a) for a in ((0,) if len(name) < 3 else (90,)) for d in (2.4, 3.0, 1.9) for dx in (0, 0.3, -0.3)]
        S.label_any(name, spots, h=h, stroke=0.26 if h > 1.3 else 0.2)
        S.label_any(name, [(x - 5.1 + dx, Y(d), a) for d in (3.0, 4.0, 5.0) for dx in (0, 0.4, -0.4) for a in ((0,) if len(name) < 3 else (90,))],
                    h=h, stroke=0.26 if h > 1.3 else 0.2, bottom=True)
    for name in CI.LED_ORDER:                           # and once more, small, at each jack's LED: it stands east of its jack, which
        if name == "STATUS":                            # is beside the next jack's name, and a light is read with the name nearest to it
            continue
        north = name[0] == "B"
        x = (RP.PORT_X[int(name[1:])] if north else RP.SOUTH_X[name]) + 5.2
        Y = (lambda d: d) if north else (lambda d: H - d)
        spots = [(x + dx, Y(d)) for d in (4.35, 4.45, 4.25, 4.6, 4.8, 5.0) for dx in (0, 0.3, 0.6, 0.9, -0.3, 1.2, -0.6)]
        n = len(S.problems)
        if S.label_any(name, spots, h=1.0, stroke=0.15) is None:
            del S.problems[n:]
            S.label_any(name, spots, h=0.9, w=0.8, stroke=0.15)
    for ref, name in (("J41", "TRIG IN"), ("J42", "TRIG OUT")):
        x, y, _ = PL.P[ref]
        S.label_any(name, [(x + 3.9 + e, y + s * (4.4 + d)) for d in (0, 0.3, 0.6, 0.9) for s in (-1, 1) for e in (0, 0.5, 1.0)], h=1.0)
    around(S, "USB", *size(fps, "J51", S), h=1.2)
    for ref, name in (("SW1", "PORT"), ("SW2", "STATE"), ("SW3", "BOOT")):
        around(S, name, *size(fps, ref, S), h=1.0)
    around(S, "STATUS", *size(fps, "D123", S))
    for ref, name in (("TP1", "5V"), ("TP2", "3V3_D"), ("TP3", "3V3_RF"), ("TP4", "3V3_S"), ("TP5", "GND")):
        around(S, name, *size(fps, ref, S))
    j = {p.GetNumber(): B(p.GetPosition()) for p in fps["J52"].Pads()}
    for num, name in (("1", "SWCLK"), ("2", "GND"), ("3", "SWDIO")):
        x, y = j[num]
        S.label_any(name, [(x + e, y + s * d, 90) for d in (2.6, 3.0, 3.4, 4.0, 5.0, 6.0) for s in (1, -1) for e in (0, 0.15, -0.15, 0.3, -0.3)], h=0.8, w=0.7)
    for ref, name in CI.NAME_OF.items():                # the RF chips by their names in the plan
        if ref not in ("U61", "U62"):
            around(S, name, *size(fps, ref, S), h=1.0, w=0.9, stroke=0.18)
    for ref, what in WHAT.items():
        around(S, what, *size(fps, ref, S), w=0.7)
    # who, what, when
    for text, y, h in BLOCK:
        S.label_any(text, [(BLOCK_X, y), (BLOCK_X, y + 0.3), (BLOCK_X + 0.5, y)], h=h, w=0.8 * h if len(text) > 40 else None,
                    stroke=0.45 if h > 2 else STROKE)
