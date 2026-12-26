#!/usr/bin/env python3
"""Every edge jack on the board against the jack's own terminals, each on its own face, and against the board's edge.

    python3 tools/jack_lands.py [BOARD.kicad_pcb]

JLCPCB does not fit the jacks, so its land pattern is laid on nothing here; tools/check_lands.py with gen/lands.json does that, but takes a leg for
soldered when there is copper on either face, and does not look where the board ends. The sizes below are from the OUTLINE on Amphenol RF's drawing 132322
rev D, not from the layout that it recommends, which gen/launch_geom.py was drawn from.
"""
import math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
BOARD = os.path.join(os.path.dirname(HERE), "hardware", "BenchRF.kicad_pcb")
try:
    import pcbnew as K
except ImportError:                                      # started with the system's Python: again, with KiCad's
    sys.path.insert(0, HERE)
    import kienv
    os.execvp(kienv.python()[0], kienv.python() + [os.path.abspath(__file__)] + sys.argv[1:])

FLANGE, LEG, PIN, LONG = 6.35, 0.81, 0.76, 3.81          # the flange is square, a leg flush with each of its sides, the pin on the axis; legs and pin equally long
BARE = 0.30                                              # the ground lands begin this far from the edge (gen/launch_geom.py): what lies before it is on none
JACKS, SEEN = 24, 0.999
off = FLANGE / 2 - LEG / 2
TERMINALS = [("1", "F", 0, PIN, 0)] + [("2", f, s * off, LEG, BARE) for f in "FB" for s in (-1, 1)]    # pad, face, across, width, from where it must lie on copper


def main(path):
    b = K.LoadBoard(path)
    outline = K.SHAPE_POLY_SET()
    if not b.GetBoardPolygonOutlines(outline, False):
        sys.exit("FAILED: the board's outline is not closed")
    v = lambda p: K.VECTOR2I(K.FromMM(p[0]), K.FromMM(p[1]))              # noqa: E731
    bad, least, n = [], {}, 0
    for fp in sorted(b.GetFootprints(), key=lambda f: f.GetReference()):
        if "132322" not in fp.GetFPIDAsString():
            continue
        n += 1
        ref, a = fp.GetReference(), fp.GetOrientation().AsRadians()
        ox, oy = K.ToMM(fp.GetPosition().x), K.ToMM(fp.GetPosition().y)
        at = lambda x, y: (ox + x * math.cos(a) + y * math.sin(a), oy - x * math.sin(a) + y * math.cos(a))    # noqa: E731  x out of the board
        board = lambda x, y: outline.Contains(v(at(x, y)))                # noqa: E731
        if fp.IsFlipped():
            bad.append("%s stands on the back" % ref)
        if any(not board(-0.01, y) or board(0.01, y) for y in (-3.1, -1.5, 0, 1.5, 3.1)):
            bad.append("%s: the board's edge is not at the flange's face" % ref)
        if any(board(x, y) for x in (0.5, 5, 9.5) for y in (-3.1, 0, 3.1)):
            bad.append("%s: its body lies over the board" % ref)
        for num, face, across, wide, start in TERMINALS:
            cu, mask = (K.F_Cu, K.F_Mask) if face == "F" else (K.B_Cu, K.B_Mask)
            pads = [p for p in fp.Pads() if p.GetNumber() == num and p.IsOnLayer(cu)]
            shapes = []
            for p in pads:
                g = K.SHAPE_POLY_SET()
                p.TransformShapeToPolygon(g, cu, 0, K.FromMM(0.001), K.ERROR_INSIDE)
                shapes.append(g)
                if not p.IsOnLayer(mask):
                    bad.append("%s: pad %s has no opening in the solder mask" % (ref, num))
                if (num == "2") != (p.GetNetname() == "GND"):
                    bad.append("%s: pad %s is on net %s" % (ref, num, p.GetNetname() or "(none)"))
            N = 50
            pts = [v(at(-start - (LONG - start) * (i + .5) / N, across + wide * ((j + .5) / N - .5))) for i in range(N) for j in range(N)]
            k = sum(any(g.Contains(q) for g in shapes) for q in pts) / len(pts)
            name = "pin" if num == "1" else "leg on the %s, %s" % ("top" if face == "F" else "bottom", "left" if across < 0 else "right")
            least[name] = min(k, least.get(name, 1))
            if k < SEEN:
                bad.append("%s: only %.0f %% of the %s lies on its pad" % (ref, 100 * k, name))
    if n != JACKS:
        bad.append("%d edge jacks found, not %d" % (n, JACKS))
    print("%d edge jacks against the outline of the 132322; on copper, the least of all: %s" % (n, ", ".join("%s %.0f %%" % (m, 100 * k) for m, k in least.items())))
    print("\n".join("FAIL  " + x for x in bad) or "ok: each at the board's edge, facing out, its pin and four legs on pads of their own face and net")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else BOARD))
