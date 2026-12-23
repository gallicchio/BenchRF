#!/usr/bin/env python3
"""The printed enclosure, drawn from the board's own placement and checked against it.

    ~/.local/micromamba/envs/em/bin/python mech/build.py           writes base, lid and buttons (.scad, .stl), checks them, exits 1 on a fault
    ... mech/build.py --check                                      the check alone, in seconds

Two halves that part at the jacks' axis, so that a board with jacks on three edges can be laid in. The solids are lists of
slabs (z0, z1, polygon): OpenSCAD extrudes them and the check cuts the same lists with every part's box, so the two cannot
differ. Frame: the board's (x = 0 the middle, y = 0 the north edge, y down); z = 0 the board's top. Millimetres.
Not printed yet.
"""
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(ROOT, "gen"), os.path.join(ROOT, "tools")]
import board_info as BI                                                 # noqa: E402
import circuit as CI                                                    # noqa: E402
import place as PL                                                      # noqa: E402
import rfplan as RP                                                     # noqa: E402

W, H, T = RP.W, RP.H, 1.6
# the jack, Amphenol 132322's drawing: flange 6.35 square and 1.65 thick, its axis 0.38 above the board's top (half the pin)
FLANGE, FLANGE_T, AXIS = 6.35, 1.65, 0.38
GAP, WALL = 0.3, 1.6                                    # board to wall; the wall
CEIL, LID = 6.0, 2.0                                    # inside height over the board, the lid's thickness
STAND, FLOOR = 4.0, 2.4                                 # under the board; the floor
Z_LID, Z_FLOOR = CEIL + LID, -(T + STAND + FLOOR)
FIT = 0.3                                               # round a flange in its opening
POST_D, SCREW_D = 7.0, 3.4
HEAD_D, HEAD_SEAT = 6.4, 5.0                            # an M3 cap head's pocket in the lid, 3 mm deep
INSERT_D, INSERT_L, INSERT_HOLE = 4.0, 4.0, 5.6         # M3 x 4 heat-set insert, 4.0 mm hole (check against the ones bought)
LID_SCREW, BOARD_SCREW = 10.0, 6.0                      # M3 x 10 through the lid at the corners, M3 x 6 on the board elsewhere
LED_HOLE, BUTTON_HOLE = 3.0, 3.6
# a plunger stands on each button under its hole: the switch's top is at 2.1 and moves 0.25 (est.)
KEY_D, KEY_FLANGE, KEY_Z = 3.0, 5.6, (2.2, 4.6, 5.5, Z_LID + 1.0)       # foot, flange from and to, top

# heights over the board's top, by footprint: from the part's data sheet, or "est." with room to spare
HEIGHT = {"0402": 0.6, "0603": 0.95, "pSemi_QFN": 0.9, "R_Array": 0.5, "WS2812B": 0.9, "DHVQFN": 1.0, "TSLP": 0.35, "TestPoint": 0.05,
          "SOT-23": 1.45, "TS-1088": 2.1, "RPi_wide": 0.6, "DSN0603": 0.35, "TSSOP": 1.2, "DFN-8": 0.8, "TYPE-C-31": 3.35, "RP2350A": 0.9,
          "AOTA": 1.05, "Crystal": 0.9, "JST_SH": 4.4, "SOIC-8": 2.2, "WSON": 0.8, "TQFN": 0.8, "SiT_PQFN": 0.9, "SMA_End": 1.4,
          "D_SMA": 2.65, "D_SOD-123": 1.35, "0805": 0.75}                                 # the M7 body 2.45 at most, and 0.2 under it

CORNERS = [h for h in PL.HOLES if abs(h[0]) > 90]
OTHERS = [h for h in PL.HOLES if h not in CORNERS]


def jacks():
    """name, reference, x, y, the outward direction"""
    out = [(n, r) + tuple(PL.P[r][:2]) for n, r in CI.JACK.items()] + [("IN", "J41") + tuple(PL.P["J41"][:2]), ("OUT", "J42") + tuple(PL.P["J42"][:2])]
    return [(n, r, x, y, (0, -1) if y < 1 else (0, 1) if y > H - 1 else (-1, 0)) for n, r, x, y in out]


def opening(x, y, d, half, reach=4.0):
    """The strip of plan through a wall at an edge."""
    if d[0]:
        return box(x - reach, y - half, x + 0.01, y + half)
    return box(x - half, min(y, y + d[1] * reach), x + half, max(y, y + d[1] * reach))


OUT = box(-W / 2 - GAP - WALL, -GAP - WALL, W / 2 + GAP + WALL, H + GAP + WALL).buffer(0)
INNER = box(-W / 2 - GAP, -GAP, W / 2 + GAP, H + GAP)
RING = OUT.difference(INNER)
circ = lambda p, d: Point(p[0], p[1]).buffer(d / 2, 48)                 # noqa: E731
SMA = unary_union([opening(x, y, d, FLANGE / 2 + FIT) for _, _, x, y, d in jacks()])
UX, UY = PL.P["J51"][:2]
USB = box(-W / 2 - 5, UY - 6.6, -W / 2 + 0.01, UY + 6.6)    # a USB-C plug's overmold is 12.35 x 6.5 at most
USB_Z = (1.65 - 3.7, 1.65 + 3.7)
SMA_Z = (AXIS - FLANGE / 2 - FIT, AXIS + FLANGE / 2 + FIT)


def vents(x0, x1, y0, y1, pitch=5.0, w=2.0):
    n = int((x1 - x0) // pitch)
    return [box(x0 + k * pitch, y0, x0 + k * pitch + w, y1) for k in range(n)]


def walls(z0, z1, cuts):
    """The ring from z0 to z1, less each (plan, its z range)."""
    zs = sorted({z0, z1} | {z for _, r in cuts for z in r if z0 < z < z1})
    out = []
    for a, b in zip(zs, zs[1:]):
        p = RING
        for plan, (u, v) in cuts:
            if u < (a + b) / 2 < v:
                p = p.difference(plan)
        out.append((a, b, p))
    return out


def base():
    hold = unary_union([circ(h, POST_D) for h in PL.HOLES])
    holes = unary_union([circ(h, INSERT_D) for h in PL.HOLES])
    z_post, z_in = -T, -(T + STAND)
    z_blind = -T - INSERT_HOLE
    vent = unary_union([v for v in vents(-85, 90, 22, 48) if v.distance(hold) > 1.0])
    floor = OUT.difference(vent)
    return ([(Z_FLOOR, z_blind, floor), (z_blind, z_in, floor.difference(holes)), (z_in, z_post, hold.difference(holes))]
            + walls(z_in, AXIS, [(SMA, SMA_Z), (USB, USB_Z)]))


def lid():
    posts = unary_union([circ(h, POST_D + 1.4) for h in CORNERS])       # wider above the board, where the head's pocket is
    foot = unary_union([circ(h, POST_D) for h in CORNERS])
    drill, heads = (unary_union([circ(h, d) for h in CORNERS]) for d in (SCREW_D, HEAD_D))
    leds = unary_union([circ(PL.P[r], LED_HOLE) for r in PL.P if r in LEDS])
    keys = unary_union([circ(PL.P[r], BUTTON_HOLE) for r in ("SW1", "SW2", "SW3")])
    vent = unary_union([v for v in vents(-50, 88, 38, 50)])
    top = OUT.difference(unary_union([leds, keys, vent]))
    z = HEAD_SEAT - 1.6                                 # the wider part begins 1.6 under the head's seat
    return ([(0.0, z, foot.difference(drill)), (z, HEAD_SEAT, posts.difference(drill)), (HEAD_SEAT, CEIL, posts.difference(heads)),
             (CEIL, Z_LID, top.difference(heads))] + walls(AXIS, CEIL, [(SMA, SMA_Z), (USB, USB_Z)]))


def buttons():
    """The three plungers where they stand in the closed case; printed apart, flange down, before the lid goes on."""
    foot, wide = (unary_union([circ(PL.P[r], d) for r in ("SW1", "SW2", "SW3")]) for d in (KEY_D, KEY_FLANGE))
    a, b, c, d = KEY_Z
    return [(a, b, foot), (b, c, wide), (c, d, foot)]


LEDS = [r for r, p in CI.build().parts.items() if "WS2812B" in p.type.footprint]


def texts():
    """(text, x, y, size, turn) engraved 0.6 deep in the lid: what the board's silkscreen says and the lid hides"""
    out = []
    for n, _, x, y, d in jacks():
        if d[0]:
            out.append(({"IN": "TRIG IN", "OUT": "TRIG OUT"}[n], x + 3.0, y, 2.8, "left"))
        else:
            out.append((n, x, y - d[1] * (6.6 if d[1] < 0 else 6.6), 3.6 if len(n) < 4 else 3.2, "center"))
    for r, n, dy in (("SW1", "PORT", 4.6), ("SW2", "STATE", 8.4), ("SW3", "BOOT", 4.6)):
        out.append((n, PL.P[r][0], PL.P[r][1] + dy, 2.6, "center"))
    out.append(("USB", UX + 3.5, UY, 2.8, "left"))
    out.append(("BenchRF", 0, 21.5, 8.0, "center"))
    out.append(("4 instruments to 8 board ports, 10 MHz to 6 GHz", 0, 28.2, 3.2, "center"))
    for k, t in enumerate(BI.LID_LIMITS):
        out.append((t, 0, 32.3 + 3.7 * k, 2.8, "center"))
    out.append(("STATUS", PL.P["D123"][0], PL.P["D123"][1] + 5.3, 1.9, "center"))
    return out


# ---- OpenSCAD
def poly(p):
    out = []
    for g in getattr(p, "geoms", [p]):
        if g.is_empty or not isinstance(g, Polygon):
            continue
        rings = [g.exterior] + list(g.interiors)
        pts, paths = [], []
        for r in rings:
            c = list(r.coords)[:-1]
            paths.append(list(range(len(pts), len(pts) + len(c))))
            pts += [[round(x, 4), round(-y, 4)] for x, y in c]
        out.append("polygon(points=%s, paths=%s);" % (json.dumps(pts), json.dumps(paths)))
    return "\n".join(out)


def scad(name, slabs, text=()):
    e = 0.005                                           # slabs overlap by this, so that they join
    s = ["// written by mech/build.py: change that, not this", "difference() {", "union() {"]
    lo, hi = min(a for a, _, _ in slabs), max(b for _, b, _ in slabs)
    for a, b, p in slabs:
        a, b = a - (e if a > lo else 0), b + (e if b < hi else 0)
        s.append("translate([0,0,%.4f]) linear_extrude(%.4f) {\n%s\n}" % (a, b - a, poly(p)))
    s.append("}")
    for t, x, y, h, al in text:
        s.append('translate([%.3f,%.3f,%.3f]) linear_extrude(2) text("%s", size=%.2f, font="DejaVu Sans:style=Bold", halign="%s", valign="center", $fn=16);'
                 % (x, -y, Z_LID - 0.6, t, h, al))
    s.append("}")
    path = os.path.join(HERE, name + ".scad")
    open(path, "w").write("\n".join(s) + "\n")
    r = subprocess.run(["openscad", "-o", path[:-5] + ".stl", path], capture_output=True, text=True)
    simple = [" ".join(l.split()) for l in r.stderr.splitlines() if "Simple" in l]
    return r.returncode == 0 and simple == ["Simple: yes"], simple or r.stderr[-300:]


# ---- the check
def text_width(t, h):
    """OpenSCAD's size is about a capital's height, which is 0.729 em in DejaVu Sans Bold."""
    from PIL import ImageFont
    f = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 1000)
    a, _, b, _ = f.getbbox(t)
    return (b - a) / 729 * h


def parts():
    """name, plan, z0, z1: every part, and what is plugged in"""
    c = CI.build()
    placed = json.load(open(os.path.join(ROOT, "build", "placement.json")))
    out = [("board", box(-W / 2, 0, W / 2, H), -T, 0.0)]
    unknown = set()
    for ref, p in c.parts.items():
        h = [v for k, v in HEIGHT.items() if k in p.type.footprint]
        if not h:
            unknown.add(p.type.footprint)
            continue
        b = placed[ref]["box"]
        q = box(*b)
        if "SMA_End" in p.type.footprint:
            q = q.intersection(box(-W / 2, 0, W / 2, H))
        out.append((ref, q, 0.0, h[0]))
    for n, r, x, y, d in jacks():
        f = FLANGE / 2
        q = box(x - FLANGE_T, y - f, x, y + f) if d[0] else box(x - f, min(y, y + d[1] * FLANGE_T), x + f, max(y, y + d[1] * FLANGE_T))
        out.append((r + " flange", q, AXIS - f, AXIS + f))
        a, b = 2.2, 14.0                                # est.: where a plug's nut (8 mm across flats, 9.24 over corners) can be
        n = 4.62
        q = box(x - b, y - n, x - a, y + n) if d[0] else box(x - n, min(y + d[1] * a, y + d[1] * b), x + n, max(y + d[1] * a, y + d[1] * b))
        out.append((r + " plug's nut", q, AXIS - n, AXIS + n))
    out.append(("USB plug's overmold", box(-W / 2 - 25, UY - 6.175, -W / 2 - 1.2, UY + 6.175), 1.65 - 3.25, 1.65 + 3.25))
    for h in OTHERS:
        out.append(("screw at (%g, %g)" % h, circ(h, 5.7), 0.0, 3.1))
    return out, unknown


def check(halves):
    bad = []
    P, unknown = parts()
    if unknown:
        bad.append("no height for " + ", ".join(sorted(unknown)))
    least = (9, "")
    for name, slabs in halves.items():
        for ref, q, z0, z1 in P:
            for a, b, p in slabs:
                dz = max(a - z1, z0 - b)                # their distance in height
                d = p.distance(q)
                touch = ref == "board" and dz >= -1e-6 or name == "buttons" and ref.startswith("SW") and dz > 0
                if dz < 0 and p.intersection(q).area > 1e-6:
                    bad.append("%s: %s cuts it between z %.2f and %.2f, %.2f mm2" % (name, ref, a, b, p.intersection(q).area))
                elif not touch:
                    g = d if dz < 0 else dz if d == 0 else (d * d + max(dz, 0) ** 2) ** 0.5
                    if g < least[0] and not (name == "lid" and "board" in ref):
                        least = (g, "%s and %s" % (name, ref))
                    if g < 0.19:
                        bad.append("%s: %s is %.2f mm from it" % (name, ref, g))
    for what, seat, length in (("lid screw", HEAD_SEAT, LID_SCREW), ("board screw", 0.0, BOARD_SCREW)):
        tip = seat - length
        grip = -T - max(tip, -T - INSERT_L)
        room = tip - (-T - INSERT_HOLE)
        print("%s M3 x %g: %.1f mm of thread in the insert, %.1f mm to the bottom of its hole" % (what, length, grip, room))
        if grip < 3.0 or room < 0.3:
            bad.append("%s: length" % what)
    # the plungers: over their switch, under the lid with play, clear of every part's body
    for a, b, p in halves["buttons"]:
        for ref, q, z0, z1 in P:
            if not ref.startswith("SW") and max(a - z1, z0 - b) < 0 and p.distance(q) < 0.3:
                bad.append("buttons: %s is %.2f mm from a plunger" % (ref, p.distance(q)))
        for za, zb, q in halves["lid"]:
            if max(a - zb, za - b) < 0 and p.distance(q) < 0.25:
                bad.append("buttons: %.2f mm from the lid between z %.1f and %.1f" % (p.distance(q), za, zb))
    if not (CEIL - KEY_Z[2] >= 0.3 and KEY_Z[0] - HEIGHT["TS-1088"] < CEIL - KEY_Z[2] and KEY_FLANGE > BUTTON_HOLE + 1):
        bad.append("buttons: the flange does not hold them, or they press the switches")
    # the lid's openings stand over what they are for, and every label clears every hole
    print("closest: %s, %.2f mm" % (least[1], least[0]))
    top = halves["lid"][3][2]
    seen = []
    for t, x, y, h, al in texts():
        w = text_width(t, h)
        x0 = x - (w / 2 if al == "center" else 0)
        q = box(x0, y - h / 2, x0 + w, y + h / 2)
        for u, r in seen:
            if r.distance(q) < 0.8:
                bad.append("lid: the texts '%s' and '%s' meet" % (u, t))
        seen.append((t, q))
        if not top.buffer(-0.4).contains(q):
            bad.append("lid: the text '%s' meets a hole or the edge" % t)
    return bad


def main():
    halves = {"base": base(), "lid": lid(), "buttons": buttons()}
    bad = check(halves)
    for x in bad:
        print("  FAULT " + x, flush=True)
    if "--check" in sys.argv:                           # the check alone, in seconds
        print("%d faults, not rendered" % len(bad))
        return 1 if bad else 0
    with ThreadPoolExecutor(len(halves)) as pool:       # OpenSCAD takes a minute or more each: side by side
        made = {n: pool.submit(scad, n, s, texts() if n == "lid" else ()) for n, s in halves.items()}
    for n, f in made.items():
        ok, msg = f.result()
        if not ok:
            bad.append("%s: OpenSCAD: %s" % (n, msg))
            print("  FAULT " + bad[-1])
    b = OUT.bounds
    print("enclosure: %.1f x %.1f x %.1f mm outside; wall's face %.2f mm beyond a flange's" % (
        b[2] - b[0], b[3] - b[1], Z_LID - Z_FLOOR, GAP + WALL - FLANGE_T))
    print("%d faults" % len(bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
