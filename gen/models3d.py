#!/usr/bin/env python3
"""Plain 3D bodies for the parts KiCad has no model of, sizes from their data sheets: boxes and cylinders in VRML.

    python3 gen/models3d.py          writes hardware/lib/BenchRF.3dshapes/*.wrl

MODEL says which model each footprint gets; gen/board.py puts them on the board. A footprint's frame: x right, y UP, z off the
board, millimetres (KiCad's VRML unit is 2.54 mm).
"""
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "hardware", "lib", "BenchRF.3dshapes")
OURS = "${KIPRJMOD}/lib/BenchRF.3dshapes/%s.wrl"
STOCK = "${KICAD10_3DMODEL_DIR}/%s"
BLACK, GOLD, WHITE, STEEL, CREAM = (0.12, 0.12, 0.12), (0.85, 0.68, 0.25), (0.93, 0.93, 0.93), (0.75, 0.75, 0.77), (0.85, 0.82, 0.7)


def box(x0, y0, z0, x1, y1, z1, col):
    p = [(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
    q = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    return p, q, col


def rod(axis_z, y0, y1, r, col, x=0.0, n=28):
    """A cylinder along y, its axis at (x, axis_z)."""
    p = [(x + r * math.cos(2 * math.pi * k / n), y, axis_z + r * math.sin(2 * math.pi * k / n)) for y in (y0, y1) for k in range(n)]
    p += [(x, y0, axis_z), (x, y1, axis_z)]              # the caps as triangles: KiCad draws a many-sided face with spikes
    q = [(k, (k + 1) % n, n + (k + 1) % n, n + k) for k in range(n)]
    q += [(2 * n, (k + 1) % n, k) for k in range(n)] + [(2 * n + 1, n + k, n + (k + 1) % n) for k in range(n)]
    q = [tuple(reversed(f)) for f in q]                  # outside out
    return p, q, col


def chip(w, l, h, col=BLACK, r=0.25, up=1):
    """A body with its dot at pin 1: at the left, upper (up = 1) or lower (-1) corner, as the footprint has it."""
    s = [box(-w / 2, -l / 2, 0.02, w / 2, l / 2, h, col)]
    y = up * (l / 2 - 0.25 - r / 2)
    return s + [box(-w / 2 + 0.25, y - r / 2, h, -w / 2 + 0.25 + r, y + r / 2, h + 0.02, WHITE)]


def sma():
    """Amphenol 132322: the footprint's frame has the board's edge at x = 0 and the jack at x > 0 (gen/launch_geom.py)."""
    a = 0.38
    s = [box(0.0, -3.175, a - 3.175, 1.65, 3.175, a + 3.175, GOLD)]
    for y in (-2.77, 2.77):
        s += [box(-3.81, y - 0.405, 0.0, 0.0, y + 0.405, 1.02, GOLD), box(-3.81, y - 0.405, -2.7, 0.0, y + 0.405, -1.63, GOLD)]
    s.append(box(-3.81, -0.38, 0.0, 0.0, 0.38, 0.76, GOLD))
    for x0, x1, r in ((1.65, 4.6, 2.6), (4.6, 9.52, 3.1)):
        p, q, c = rod(a, x0, x1, r, GOLD)
        s.append(([(y, x, z) for x, y, z in p], [tuple(reversed(f)) for f in q], c))
    return s


SHAPES = {
    "SMA_132322": sma(),
    "WS2812B-2020": [box(-1.1, -1.0, 0.02, 1.1, 1.0, 0.84, WHITE), box(-0.75, -0.75, 0.84, 0.75, 0.75, 0.86, CREAM)],
    "DHVQFN-16": chip(2.5, 3.5, 0.95),
    "SiT_3225": chip(3.2, 2.5, 0.75, up=-1),
    "DSN0603": [box(-0.3, -0.15, 0.0, 0.3, 0.15, 0.3, BLACK)],
    "TSLP-2-20": [box(-0.5, -0.3, 0.0, 0.5, 0.3, 0.31, BLACK)],
    "TQFN-32_5x5": chip(5.0, 5.0, 0.75),
    "QFN-60_7x7": chip(7.0, 7.0, 0.9),
    "AOTA-2016": [box(-1.0, -0.8, 0.02, 1.0, 0.8, 1.0, BLACK)],
    "USB-C_HRO": [box(-4.47, -3.65, 0.0, 4.47, 3.65, 3.26, STEEL), box(-4.0, -3.67, 0.6, 4.0, -3.64, 2.7, BLACK)],
}
MODEL = {
    "SMA_EndLaunch_Amphenol_132322": OURS % "SMA_132322",
    "pSemi_QFN-24-1EP_4x4mm_P0.5mm_EP2.75mm": STOCK % "Package_DFN_QFN.3dshapes/QFN-24-1EP_4x4mm_P0.5mm_EP2.7x2.7mm.step",
    "LED_WS2812B-2020_PLCC4_2.0x2.0mm": OURS % "WS2812B-2020",
    "DHVQFN-16-1EP_2.5x3.5mm_P0.5mm_EP1x2mm": OURS % "DHVQFN-16",
    "Oscillator_SMD_SiT_PQFN-4Pin_3.2x2.5mm": OURS % "SiT_3225",
    "Nexperia_DSN0603-2_0.6x0.3mm_P0.4mm": OURS % "DSN0603",
    "Infineon_TSLP-2-20": OURS % "TSLP-2-20",
    "TQFN-32-1EP_5x5mm_P0.5mm_EP3.1x3.1mm": OURS % "TQFN-32_5x5",
    "RP2350A_QFN-60_7x7mm_P0.4mm_RPi": OURS % "QFN-60_7x7",
    "L_Abracon_AOTA-B201610_RPi": OURS % "AOTA-2016",
    "USB_C_Receptacle_HRO_TYPE-C-31-M-12": OURS % "USB-C_HRO",
    "C_0402_RPi_wide": STOCK % "Capacitor_SMD.3dshapes/C_0402_1005Metric.step",
}


def write():
    os.makedirs(OUT, exist_ok=True)
    for name, solids in SHAPES.items():
        s = ["#VRML V2.0 utf8"]
        for p, q, c in solids:
            s.append("Shape { appearance Appearance { material Material { diffuseColor %g %g %g specularColor 0.2 0.2 0.2 shininess 0.3 } }\n"
                     "geometry IndexedFaceSet { solid FALSE coord Coordinate { point [ %s ] }\ncoordIndex [ %s ] } }" % (
                         c + (", ".join("%.5f %.5f %.5f" % tuple(v / 2.54 for v in a) for a in p),
                              ", ".join(", ".join(map(str, f)) + ", -1" for f in q))))
        open(os.path.join(OUT, name + ".wrl"), "w").write("\n".join(s) + "\n")


if __name__ == "__main__":
    write()
    print("%d models in hardware/lib/BenchRF.3dshapes" % len(SHAPES))
