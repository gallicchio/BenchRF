#!/usr/bin/env python3
"""Where every part stands that gen/rfplan.py does not place: ref -> (x, y, rotation). All parts are on the top.

The board's frame is rfplan's: millimetres, x = 0 the middle, y = 0 the north edge, y down; rotation counter-clockwise.
A switch's small parts are given once, in the switch's own upright frame (loc), and turn with it.
"""
import collections
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import circuit as CI                                                    # noqa: E402
import rfplan as RP                                                     # noqa: E402

P = collections.OrderedDict()
W, H = RP.W, RP.H
HOLES = [(-95.5, 5.0), (95.5, 5.0), (-95.7, 58.5), (95.7, 58.5), (14.0, 11.0), (-29.0, 64.0), (29.0, 64.0)]     # M3
FIDUCIALS = [(-91.25, 11.0), (92.5, 13.5), (95.0, 64.5)]        # the assembler's marks: as far apart as there is room, not in a line, 5 mm and more from the edges
FID_D, FID_OPEN, FID_KEEP = 1.0, 2.0, 2.3               # the dot, the mask's opening, the circle without other copper (JLCPCB: 1 mm in 2)
HOLE_CLEAR = 0.5                                        # from the wall to any copper, on every layer
HOLE_D, HOLE_KEEP = 3.2, 3.5                            # drill; a 7 mm circle for the head and the standoff


def put(ref, x, y, rot=0):
    assert ref not in P, ref
    P[ref] = (round(x, 4), round(y, 4), rot % 360)


def loc(chip, ref, lx, ly, lrot=0):
    """A part in the upright frame of an RF chip."""
    x, y, a = RP.PLACE[chip]
    dx, dy = RP.rot((lx, ly), a)
    put(ref, x + dx, y + dy, a + lrot)


def rf_chips():
    for name, at in RP.PLACE.items():
        put(CI.REF[name], *at)


STD_AT = {"RF1": (-1.73, -2.9, 180), "RF8": (1.73, -2.9, 0), "RF7": (3.23, -0.75, 0), "RF2": (-3.23, -0.75, 180)}


def switch_parts():
    for sw, thr in RP.THROWS.items():
        n = CI.REF[sw][1:]
        loc(sw, "RN%s" % n, 0.5, 3.8, 270)              # pads 4 to 1 face V1 to V4
        loc(sw, "C%s2" % n, -1.1, 3.3, 270)             # 100 pF, then 100 nF, at VDD (pin 8)
        even_e = sw[0] == "E" and int(sw[1]) % 2 == 0   # there the jack's line passes on that side
        loc(sw, "C%s1" % n, *((2.4, 3.7) if even_e else (-2.02, 3.3)), 270)
        for t, w in thr.items():
            if w in ("LOAD", "R100", "R25"):
                loc(sw, "R%s%d" % (n, {"LOAD": 1, "R100": 2, "R25": 3}[w]), *STD_AT[t])


def jacks():
    for name, ref in CI.JACK.items():
        north = name[0] == "B"
        x = RP.PORT_X[int(name[1:])] if north else RP.SOUTH_X[name]
        put(ref, x, 0.0 if north else H, 90 if north else 270)      # the footprint's +x points out of the board
        (cx, cy), _, _ = RP.cap_pads(name)
        put("C12%s" % ref[1:].zfill(2), cx, cy, 270 if north else 90)   # pad 1 on the jack's side
        s = 1 if north else -1
        if north:
            put("D%s" % ref[1:], x + (0.325 if int(name[1:]) % 2 else -0.325), 7.15, 0 if int(name[1:]) % 2 else 180)
        if name[0] in "BI":                             # the DC tap: 1 M from the jack's pad of the capacitor
            n = "8%s" % ref[1:].zfill(2)
            yj = cy - s * 0.48
            put("R%s1" % n, x + 1.26, yj, 0)
            put("R%s2" % n, x + 2.75, cy + s * 0.25, 90)
            put("R%s3" % n, x + 3.70, cy + s * 0.25, 270)
            put("C%s1" % n, x + 4.65, cy + s * 0.25, 270)
            if name in CI.BLEED:
                e = -1 if int(name[1:]) % 2 else 1      # the 10 k to ground, its first pad on the line after the slant: as solved, sim/field
                put("R%s4" % n, x + e * 3.41, 11.30, 0 if e > 0 else 180)


def leds():
    for k, name in enumerate(CI.LED_ORDER):
        n = k + 1
        if name == "STATUS":
            x, y, rot, c = -56.5, 5.0, 0, (-54.2, 5.0, 90)
        elif name[0] == "B":
            x, y, rot = RP.PORT_X[int(name[1:])] + 5.2, 2.5, 180
            c = (x + 1.8, y, 90)
        else:
            x, y, rot = RP.SOUTH_X[name] + 5.2, H - 2.5, 0
            c = (x + 1.8, y, 90)
        put("D1%02d" % n, x, y, rot)
        put("C10%02d" % n, *c)


def chain():
    for k in range(8):                                  # between the columns of ports
        put("U7%d" % (k + 1), RP.PORT_X[k + 1] + 7.0, 21.2, 90)
        put("C7%d1" % (k + 1), RP.PORT_X[k + 1] + 5.7, 17.6, 0)
    for ref, x, y, rot, cx, cy in (("U79", 62.5, 53.5, 0, 63.1, 50.6), ("U80", 12.6, 56.6, 0, 13.2, 53.7),
                                   ("U81", 0.0, 63.3, 90, -3.0, 62.6), ("U82", -12.6, 56.6, 0, -12.0, 53.7),
                                   ("U83", -62.5, 53.5, 0, -61.9, 50.6)):
        put(ref, x, y, rot)
        put("C%s1" % ref[1:], cx, cy, 90 if rot else 0)


def link():
    for ref, x in (("61", 0), ("62", 1)):
        c = (-6.6, 56.75) if not x else (0.3, 54.6)         # the second's stand north of the gap its control lines need
        put("C%s2" % ref, c[0], c[1], 180)
        put("C%s1" % ref, c[0], c[1] - (1.3 if not x else 1.05), 180)
        put("R%s1" % ref, -3.3 if not x else 3.3, 53.6, 0)


def meter():
    """Instrument 1's detector, west of its mode switch: the line runs straight through the pad into the chip."""
    y = RP.METER_Y
    put("R631", -27.2, y - 0.48, 90)
    put("R632", -28.48, y, 180)
    put("R633", -29.75, y - 0.48, 90)
    put("C631", -31.0, y, 180)
    put("U63", -33.6, y - 0.75, 180)
    put("C632", -36.1, y + 0.55, 180)
    put("C635", -36.1, y - 0.48, 180)
    put("R634", -36.1, y - 1.51, 180)
    put("C634", -36.1, y + 1.58, 180)
    put("C633", -31.2, y - 1.6, 0)
    put("R635", -33.6, y - 3.2, 0)
    put("C636", -31.4, y - 3.2, 0)


def reflectometer():
    """The source's splitter, east of instrument 4's mode switch, and the detector north of it."""
    x, y = RP.STAR
    put("R661", x - 0.96, y, 180)
    put("R660", x + 0.96, y, 180)
    put("R662", x, y - 1.28, 90)
    put("R641", x + 0.48, y - 2.6, 0)
    put("R642", x, y - 3.9, 90)
    put("R643", x + 0.48, y - 5.17, 0)
    put("C641", x, y - 6.42, 90)
    put("U64", x + 0.75, y - 8.9, 90)
    for k, r in enumerate(("C642", "C645", "R644", "R645", "C646")):
        put(r, x - 0.4 + 1.03 * k, y - 11.6, 90)
    put("C643", x + 2.3, y - 6.5, 0)
    put("C644", x - 2.0, y - 9.6, 90)


S = (68.0, 38.0)                                        # the synthesizer


def synthesizer():
    x, y = S
    put("U65", x, y, 0)
    # the output, south: 49.9 up to the supply on each side, the blocking capacitors in line
    put("C666", x - 0.8, y + 4.6, 270)
    put("C667", x + 0.8, y + 4.6, 270)
    put("R657", x - 2.1, y + 4.4, 0)
    put("R658", x + 2.1, y + 4.4, 180)
    put("R659", x + 0.8, y + 6.6, 270)
    put("C652", x - 2.2, y + 3.36, 180)                 # pin 10
    put("C653", x + 2.2, y + 3.36, 0)                   # pins 14 to 16
    # west: control lines, the charge pump and its filter
    for k, r in enumerate(("R671", "R672", "R673", "R674")):
        put(r, x - 5.4, y - 3.7 + 1.03 * k, 0)
    put("R651", x - 7.6, y - 0.6, 0)
    put("C651", x - 4.15, y + 0.55, 180)                  # pin 6
    put("C661", x - 4.15, y + 1.7, 180)                 # pin 7: the pump's own capacitor
    put("R654", x - 6.0, y + 2.4, 270)
    put("C662", x - 7.05, y + 2.4, 90)
    # east: the oscillator's supply, its filters and the tuning node
    put("C654", x + 4.1, y + 2.65, 0)                    # pin 17
    put("C658", x + 4.1, y + 1.45, 0)                   # pin 19
    put("C663", x + 4.1, y + 0.25, 0)                   # pin 20
    put("R655", x + 6.4, y + 0.25, 180)
    put("R653", x + 4.1, y - 0.95, 0)                   # pin 22
    put("C659", x + 4.1, y - 2.0, 0)                   # pin 23
    put("C660", x + 4.1, y - 3.05, 0)                   # pin 24
    # north: the reference, lock detect, enable
    put("C665", x - 0.3, y - 4.2, 270)
    put("R656", x - 0.3, y - 6.2, 270)
    put("Y2", x - 1.4, y - 9.2, 180)
    put("C664", x - 4.3, y - 9.2, 90)
    put("C655", x + 0.75, y - 4.2, 90)                  # pin 28
    put("C656", x - 1.95, y - 4.2, 90)                  # pin 32
    put("R677", x - 1.4, y - 6.3, 270)
    put("R675", x + 1.8, y - 4.4, 270)
    put("R676", x + 2.83, y - 4.8, 270)
    put("R652", x + 3.86, y - 5.3, 90)
    put("C657", x + 7.6, y + 2.65, 0)
    # its regulator
    put("U4", x + 10.0, y - 6.0, 0)
    put("C41", x + 7.3, y - 6.0, 90)
    put("C42", x + 12.9, y - 6.6, 90)
    put("R907", x + 10.0, y - 3.6, 0)
    put("R941", x + 10.0, y + 0.2, 0)
    put("R942", x + 10.0, y + 1.3, 0)
    put("TP4", x + 14.0, y - 3.0, 0)


U1 = (-85.0, 34.0)


def controller():
    """GPiBridge's block, part for part, at its offsets from the chip (Raspberry Pi's core regulator and crystal)."""
    x, y = U1
    put("U1", x, y, 180)
    for r, dx, dy, a in (
            ("L1", -2.0, 7.2, 180), ("C13", -2.0, 5.55, 180), ("C12", -2.0, 4.61, 180), ("C11", -4.2, 5.05, 90),
            ("R11", -4.2, 6.9, 90), ("C14", 7.75, 3.65, 270), ("C15", 3.6, -7.65, 90), ("C16", -5.1, 1.35, 180),
            ("C60", 4.6, 3.65, 270), ("C61", 5.65, 3.65, 270), ("C62", 6.7, 3.65, 270), ("C63", -3.6, -5.6, 180),
            ("C64", -5.1, 0.3, 180), ("C65", -5.1, 3.45, 180), ("C66", 2.2, 7.4, 270), ("C67", 3.25, 7.4, 270),
            ("C68", -5.1, 2.4, 180), ("Y1", -0.05, -7.8, 90), ("C17", 2.3, -6.7, 90), ("C18", -3.45, -7.8, 270),
            ("R12", -2.4, -7.8, 90), ("R14", 0.1, 7.4, 270), ("R13", 1.15, 7.4, 270), ("R15", 3.7, 10.1, 270),
            ("SW3", 6.0, 13.0, 0), ("R905", -5.9, 7.95, 0), ("R906", -5.6, 11.05, 0), ("J51", -12.55, 10.0, 270),
            ("R908", -5.0, 13.7, 0), ("C906", -2.0, 14.3, 270), ("D51", -2.4, 10.6, 90)):
        put(r, x + dx, y + dy, a)
    put("J52", x + 11.0, y - 9.5, 0)
    put("U94", x - 2.5, y - 15.6, 0)
    put("C943", x - 2.5, y - 19.1, 0)
    put("R943", x - 5.1, y - 19.1, 0)
    put("SW1", -76.0, 5.0, 0)
    put("SW2", -66.0, 5.0, 0)


def power():
    x, y = U1
    put("U2", -79.6, 53.6, 0)                           # the controller's
    put("C21", -82.4, 53.6, 90)
    put("C22", -76.7, 53.0, 90)
    put("U3", -70.0, 53.6, 0)                           # the RF side's
    put("C31", -72.8, 53.6, 90)
    put("C32", -67.1, 53.0, 90)
    put("D100", -70.0, 46.5, 180)                       # the LEDs' supply: the anode towards the USB's end
    put("C1000", -65.4, 46.5, 0)
    put("R1000", -65.4, 47.6, 0)
    put("D90", -79.0, 50.2, 0)                         # its cathode at the regulators' end
    put("TP1", -86.5, 54.5, 0)
    put("TP2", -74.4, 50.0, 0)
    put("TP3", -65.0, 49.5, 0)
    put("TP5", -89.5, 54.5, 0)
    put("R951", -86.0, 51.0, 0)
    put("R952", -86.0, 52.1, 0)


def trigger():
    for ref, yj in (("J41", 15.0), ("J42", 29.0)):
        put(ref, -W / 2, yj, 180)
    put("D41", -94.8, 18.3, 90)
    put("R902", -94.0, 11.3, 0)
    put("R901", -94.0, 12.4, 0)
    put("U5", -94.2, 22.2, 0)
    put("C905", -91.2, 23.6, 90)
    put("C907", -91.6, 13.6, 0)
    put("R903", -94.2, 24.6, 0)
    put("R904", -94.3, 29.0, 0)
    put("D42", -94.8, 32.2, 90)


def sensing():
    put("U91", -28.0, 10.8, 90)
    put("C911", -29.1, 5.72, 0)                       # at pin 16, the supply
    put("C912", -26.85, 5.72, 180)                    # its reference, at pin 10
    put("U92", -13.8, 64.2, 0)
    put("C921", -10.4, 60.9, 0)
    put("C922", -11.5, 67.9, 0)
    put("C941", -17.6, 60.6, 0)
    put("C951", -15.6, 60.6, 0)
    put("U96", -42.0, 10.8, 90)                         # the DC taps' buffers: B1 to B4, B5 to B8, I1 to I4
    put("C961", -42.0, 15.95, 0)                        # at pin 4, the supply
    put("U97", -14.0, 10.8, 90)
    put("C971", -14.0, 15.95, 0)
    put("U98", 14.0, 63.6, 0)
    put("C981", 9.6, 63.6, 90)
    put("U93", 28.0, 9.0, 0)
    put("C931", 28.0, 11.3, 0)
    for k, r in enumerate(("R931", "R932", "R701", "R704")):
        put(r, -68.0, 22.0 + 1.03 * k, 0)
    for k, r in enumerate(("R703", "R705", "R706", "R702", "R707", "R708", "R709", "R710")):       # at the controller, in the order of its pins
        put(r, -74.5, 31.0 + 1.03 * k, 0)
    put("R711", -63.26, 56.6, 180)


for _f in (rf_chips, switch_parts, jacks, leds, chain, link, meter, reflectometer, synthesizer, controller, power, trigger, sensing):
    _f()


def main():
    c = CI.build()
    gone = [r for r in c.parts if r not in P]
    extra = [r for r in P if r not in c.parts]
    print("%d placed of %d; not placed: %s; not in the circuit: %s" % (len(P), len(c.parts), gone, extra))
    return 1 if gone or extra else 0


if __name__ == "__main__":
    sys.exit(main())
