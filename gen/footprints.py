#!/usr/bin/env python3
"""The footprints KiCad's library does not have, written from the makers' drawings into hardware/lib/BenchRF.pretty.

    python3 gen/footprints.py

  pSemi_QFN-24-1EP_4x4mm_P0.5mm_EP2.75mm   the switch and the attenuator. PE42482 data sheet figure 24 (and PE43711's
      figure 36, the same drawing): pads 0.30 x 0.60, 4.40 over them, paddle 2.75 square. Nine paste windows on the
      paddle (56 %), nine 0.25 mm vias under it: JLCPCB fills and caps the vias of a six-layer board.
  Infineon_TSLP-2-20                       the ESD diode. ESD103-B1-02 data sheet figure 14: 0.6 x 0.35, 0.3 between
  SMA_EndLaunch_Amphenol_132322            the jacks. gen/launch_geom.py
  the RP2354A's and its inductor's         Raspberry Pi's minimal board, as GPiBridge built them: gen/rpi_minimal
"""
import os
import shutil
import sys
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import board_info as BI                                                 # noqa: E402
import launch_geom as LG                                                # noqa: E402
import rfplan as RP                                                     # noqa: E402

OUT = os.path.join(BI.HW, "lib", BI.NAME + ".pretty")


class FP:
    def __init__(self, name, descr, ref_at=(0, -3), val_at=(0, 3), attr="smd"):
        self.name, self.n = name, 0
        self.s = ['(footprint "%s"\n\t(version 20240108)\n\t(generator "benchrf")\n\t(layer "F.Cu")\n' % name,
                  '\t(descr "%s")\n\t(attr %s)\n' % (descr, attr)]
        for what, txt, at, lay in (("Reference", "REF**", ref_at, "F.SilkS"), ("Value", name, val_at, "F.Fab")):
            self.s.append('\t(property "%s" "%s" (at %g %g 0) (layer "%s") (uuid "%s") (effects (font (size 0.8 0.8) '
                          '(thickness 0.12))))\n' % (what, txt, at[0], at[1], lay, self.u()))

    def u(self):
        self.n += 1
        return str(uuid.uuid5(uuid.NAMESPACE_URL, "BenchRF/%s/%d" % (self.name, self.n)))

    def pad(self, num, x, y, w, h, layers='"F.Cu" "F.Paste" "F.Mask"', shape="rect", extra=""):
        self.s.append('\t(pad "%s" smd %s (at %.4f %.4f) (size %.4f %.4f) (layers %s)%s (uuid "%s"))\n'
                      % (num, shape, x, y, w, h, layers, extra, self.u()))

    def via(self, num, x, y, d=0.45, drill=0.25):
        self.s.append('\t(pad "%s" thru_hole circle (at %.4f %.4f) (size %g %g) (drill %g) (layers "*.Cu") '
                      '(zone_connect 2) (uuid "%s"))\n' % (num, x, y, d, d, drill, self.u()))

    def line(self, x0, y0, x1, y1, layer, w=0.1):
        self.s.append('\t(fp_line (start %.4f %.4f) (end %.4f %.4f) (stroke (width %.3f) (type solid)) (layer "%s") '
                      '(uuid "%s"))\n' % (x0, y0, x1, y1, w, layer, self.u()))

    def rect(self, x0, y0, x1, y1, layer, w=0.05):
        for a in ((x0, y0, x1, y0), (x1, y0, x1, y1), (x1, y1, x0, y1), (x0, y1, x0, y0)):
            self.line(*a, layer, w)

    def dot(self, x, y, r, layer="F.SilkS"):
        self.s.append('\t(fp_circle (center %g %g) (end %g %g) (stroke (width 0.1) (type solid)) (fill solid) (layer "%s") '
                      '(uuid "%s"))\n' % (x, y, x + r, y, layer, self.u()))

    def save(self):
        self.s.append(")\n")
        open(os.path.join(OUT, self.name + ".kicad_mod"), "w").write("".join(self.s))
        print("  ", self.name)


def qfn24():
    f = FP("pSemi_QFN-24-1EP_4x4mm_P0.5mm_EP2.75mm", "pSemi 24-lead QFN 4 x 4 x 0.85 mm, the maker's land: PE42482 data sheet "
           "DOC-75785-5 figure 24", (0, -3.1), (0, 3.1))
    for n, (x, y) in sorted(RP.SW_PIN.items()):
        w, h = (0.60, 0.30) if abs(x) > 1.6 else (0.30, 0.60)
        f.pad(str(n), x, y, w, h, extra=" (solder_mask_margin 0.03)")
    f.pad("25", 0, 0, 2.75, 2.75, '"F.Cu" "F.Mask"', extra=" (zone_connect 2)")
    for i in (-0.9, 0, 0.9):
        for j in (-0.9, 0, 0.9):
            f.pad("", i, j, 0.68, 0.68, '"F.Paste"')
            f.via("25", i, j)
    f.rect(-2, -2, 2, 2, "F.Fab", 0.1)
    f.rect(-2.35, -2.35, 2.35, 2.35, "F.CrtYd")
    f.dot(-2.55, -1.62, 0.12)                           # pin 1, outside its corner
    f.save()


def tslp2():
    f = FP("Infineon_TSLP-2-20", "Infineon TSLP-2-20, 1.0 x 0.6 mm: ESD103-B1-02 data sheet figure 14", (0, -1.2), (0, 1.2))
    for n, x in (("1", -0.325), ("2", 0.325)):
        f.pad(n, x, 0, 0.35, 0.6, '"F.Cu" "F.Mask"')
        f.pad("", x, 0, 0.28, 0.45, '"F.Paste"')
    f.rect(-0.5, -0.3, 0.5, 0.3, "F.Fab", 0.05)
    f.rect(-0.7, -0.5, 0.7, 0.5, "F.CrtYd")
    f.save()


def sma():
    f = FP("SMA_EndLaunch_Amphenol_132322", "SMA end-launch jack, Amphenol RF 132322 (LCSC C42394535), 1.57 mm board, the "
           "maker's layout; the launch (voids, taper, vias) is the board's: gen/launch_geom.py", (-2.2, -4.4), (4.0, 4.4))
    # No paste: the jack clamps the edge and goes on with an iron after the oven. Paste would leave a dome of solder on each land,
    # and the slot is 1.73 mm for a board of up to 1.70.
    f.pad("1", -LG.PAD_LEN / 2, 0.0, LG.PAD_LEN, LG.PAD_W, '"F.Cu" "F.Mask"')
    gx = -(LG.GPAD_X0 + LG.GPAD_LEN / 2)
    for side in "FB":
        for sy in (-1, 1):
            f.pad("2", gx, sy * LG.PITCH, LG.GPAD_LEN, LG.GPAD_W, '"%s.Cu" "%s.Mask"' % (side, side))
    h = LG.FLANGE / 2
    f.rect(0.0, -h, LG.BODY_LEN, h, "F.Fab", 0.1)
    f.rect(-LG.PIN_LEN, -LG.PIN_D / 2, 0.0, LG.PIN_D / 2, "F.Fab", 0.05)
    for lay in ("F.CrtYd", "B.CrtYd"):
        f.rect(-(LG.PAD_LEN + 0.3), -(h + 0.25), LG.BODY_LEN + 0.25, h + 0.25, lay)
    f.save()


def main():
    os.makedirs(OUT, exist_ok=True)
    qfn24()
    tslp2()
    sma()
    for n in ("RP2350A_QFN-60_7x7mm_P0.4mm_RPi", "L_Abracon_AOTA-B201610_RPi", "C_0402_RPi", "C_0402_RPi_wide", "R_0402_RPi"):
        src = os.path.join(HERE, "rpi_minimal", "footprints", n + ".kicad_mod")
        shutil.copy(src, OUT)
        if n.startswith("RP2350A"):                     # it draws smaller paste openings; the pads' own would lie on top (Astra 40)
            q = os.path.join(OUT, n + ".kicad_mod")
            t = open(q, encoding="utf-8").read()
            assert t.count('(layers "F.Cu" "F.Mask" "F.Paste")') == 60 and t.count('(layer "F.Paste")') >= 60
            open(q, "w", encoding="utf-8").write(t.replace('(layers "F.Cu" "F.Mask" "F.Paste")', '(layers "F.Cu" "F.Mask")'))
        print("  ", n)


if __name__ == "__main__":
    main()
