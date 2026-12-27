#!/usr/bin/env python3
"""Make hardware/BenchRF.kicad_pcb from the circuit (gen/circuit.py), the placement (gen/rfplan.py, gen/place.py) and the
copper (gen/copper.py), then the silkscreen (gen/silk.py).

    python3 gen/board.py                 place, lay the RF lines, route, pour, silk, save
    python3 gen/board.py --place         parts only, for floorplanning
    python3 gen/board.py --planned       everything but the router
    python3 gen/board.py --silk          the silkscreen again on the board as it is routed (seconds)

Runs inside KiCad's own Python (it starts itself there through tools/kienv.py), so pcbnew does every rotation and pad
transform. After GPiBridge's gen/board.py. Board coordinates are rfplan's: x = 0 the middle, y = 0 the north edge, y down.
"""
import json
import math
import os
import re
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, HERE)

if "--inside" not in sys.argv:
    import subprocess
    import kienv
    import json
    first, left = os.path.join(HERE, "route_first.json"), os.path.join(ROOT, "build", "unrouted.json")
    for turn in range(5):
        if os.path.exists(left):
            os.remove(left)
        r = subprocess.run(kienv.python() + ["-u", os.path.abspath(__file__), "--inside"] + sys.argv[1:], cwd=ROOT, text=True,
                           stderr=subprocess.PIPE, env=dict(os.environ, PYTHONHASHSEED="0"))
        sys.stderr.write("\n".join(l for l in r.stderr.splitlines() if "Font '" not in l))
        lost = json.load(open(left)) if os.path.exists(left) else []
        if not lost:
            break
        # a net that found no way goes before the others and the board is routed again: the list is kept, so the next build
        # of the same board succeeds at once
        old = json.load(open(first)) if os.path.exists(first) else []
        json.dump(lost + [n for n in old if n not in lost], open(first, "w"))
        print("== routed again with %s first" % ", ".join(lost), flush=True)
    sys.exit(r.returncode)

import pcbnew                                                           # noqa: E402
import board_info as BI                                                 # noqa: E402
import circuit as CI                                                    # noqa: E402
import launch_geom as LG                                                # noqa: E402
import place as PL                                                      # noqa: E402
import rfplan as RP                                                     # noqa: E402
import stack                                                            # noqa: E402

ORIGIN = (150.0, 60.0)                                  # board (0, 0) on KiCad's page (A3 landscape)
CORNER = 2.0
STOCK_FP = {("R", "0402"): "Resistor_SMD:R_0402_1005Metric", ("C", "0402"): "Capacitor_SMD:C_0402_1005Metric",
            ("C", "0603"): "Capacitor_SMD:C_0603_1608Metric", ("R", "0603"): "Resistor_SMD:R_0603_1608Metric",
            ("R", "0805"): "Resistor_SMD:R_0805_2012Metric"}


def mm(v):
    return pcbnew.FromMM(float(v))


def P(x, y):
    return pcbnew.VECTOR2I(mm(ORIGIN[0] + x), mm(ORIGIN[1] + y))


def B(v):
    return (pcbnew.ToMM(v.x) - ORIGIN[0], pcbnew.ToMM(v.y) - ORIGIN[1])


def fpid(t):
    return STOCK_FP.get((t.prefix, t.footprint), t.footprint)


def load_fp(name):
    import kienv
    lib, n = name.split(":")
    base = os.path.join(BI.HW, "lib") if lib == BI.NAME else os.path.join(kienv.share(), "footprints")
    fp = pcbnew.FootprintLoad(os.path.join(base, lib + ".pretty"), n)
    if fp is None:
        raise SystemExit("footprint %s not found" % name)
    fp.SetFPID(pcbnew.LIB_ID(lib, n))
    return fp


SEEDS = set()


def seed(what):
    """KiCad's UUID generator restarted from a seed named for what comes next, so that an unchanged part keeps its lines."""
    n = zlib.crc32(("benchrf:" + what).encode()) or 1
    assert n not in SEEDS, what
    SEEDS.add(n)
    pcbnew.KIID.SeedGenerator(n)


def setup(board):
    board.SetCopperLayerCount(stack.N)
    ds = board.GetDesignSettings()
    ds.SetBoardThickness(mm(1.6))
    import project
    L = project.LIMITS
    ds.m_MinClearance = mm(L["min_clearance"])
    ds.m_HoleClearance = mm(L["min_hole_clearance"])
    ds.m_HoleToHoleMin = mm(L["min_hole_to_hole"])
    ds.m_CopperEdgeClearance = mm(L["min_copper_edge_clearance"])
    ds.m_TrackMinWidth = mm(L["min_track_width"])
    ds.m_ViasMinSize = mm(L["min_via_diameter"])
    ds.m_MinThroughDrill = mm(L["min_through_hole_diameter"])
    ds.SetAuxOrigin(P(-RP.W / 2, RP.H))
    ds.SetGridOrigin(P(-RP.W / 2, RP.H))


def outline(board):
    x0, x1, h, r = -RP.W / 2, RP.W / 2, RP.H, CORNER

    def shape(kind):
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(kind)
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(mm(0.1))
        return s
    for a, b in (((x0 + r, 0), (x1 - r, 0)), ((x1, r), (x1, h - r)), ((x1 - r, h), (x0 + r, h)), ((x0, h - r), (x0, r))):
        s = shape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(P(*a))
        s.SetEnd(P(*b))
        board.Add(s)
    for cx, cy, a0 in ((x0 + r, r, 180), (x1 - r, r, 270), (x1 - r, h - r, 0), (x0 + r, h - r, 90)):
        s = shape(pcbnew.SHAPE_T_ARC)
        s.SetCenter(P(cx, cy))
        s.SetStart(P(cx + r * math.cos(math.radians(a0)), cy + r * math.sin(math.radians(a0))))
        s.SetArcAngleAndEnd(pcbnew.EDA_ANGLE(90, pcbnew.DEGREES_T), True)
        board.Add(s)


def give_model(fp):
    """A 3D body for a footprint that brings none that exists (gen/models3d.py)."""
    import models3d
    name = models3d.MODEL.get(str(fp.GetFPID().GetLibItemName()))
    if name:
        fp.Models().clear()
        m = pcbnew.FP_3DMODEL()
        m.m_Filename = name
        fp.Add3DModel(m)


def place_parts(board, c):
    netinfo = {}
    for name in sorted(c.nets):
        ni = pcbnew.NETINFO_ITEM(board, name)
        board.Add(ni)
        netinfo[name] = ni
    fps = {}
    names = {i.type: {p.num: p.name for p in i.type.pins} for i in c.parts.values()}
    for ref in sorted(c.parts):
        inst = c.parts[ref]
        seed(ref)
        fp = load_fp(fpid(inst.type))
        fp.SetReference(ref)
        fp.SetValue(inst.value or "")
        if inst.type.lcsc:
            fp.SetField("LCSC", inst.type.lcsc)
            f = fp.GetField("LCSC")
            f.SetVisible(False)
            f.SetLayer(pcbnew.F_Fab)
        board.Add(fp)
        give_model(fp)
        x, y, rot = PL.P[ref]
        fp.SetOrientationDegrees(rot)
        fp.SetPosition(P(x, y))
        if inst.dnp:
            fp.SetDNP(True)
        for pad in fp.Pads():
            n = inst.net.get(pad.GetNumber())
            if n is None and pad.GetNumber() in ("SH", "S1", "MP"):
                n = "GND"
            if n:
                pad.SetNet(netinfo[n])
            elif pad.GetNumber() in names[inst.type]:   # an open pin: the name the schematic gives it
                q = "unconnected-(%s-%s-Pad%s)" % (ref, names[inst.type][pad.GetNumber()].replace("/", "{slash}"), pad.GetNumber())
                if q not in netinfo:
                    netinfo[q] = pcbnew.NETINFO_ITEM(board, q)
                    board.Add(netinfo[q])
                pad.SetNet(netinfo[q])
        fps[ref] = fp
    for k, (x, y) in enumerate(PL.HOLES):
        seed("H%d" % (k + 1))
        fp = load_fp("MountingHole:MountingHole_3.2mm_M3")
        fp.SetReference("H%d" % (k + 1))
        fp.SetValue("M3")
        fp.SetAttributes(fp.GetAttributes() | pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES | pcbnew.FP_BOARD_ONLY)
        board.Add(fp)
        fp.SetPosition(P(x, y))
        for pad in fp.Pads():
            pad.SetLocalClearance(mm(PL.HOLE_CLEAR))    # the planes too: a steel screw goes in, and 3.3 V stood 0.2 mm from the wall
        fps["H%d" % (k + 1)] = fp
    return fps, netinfo


def fiducials(board):
    """Three marks for the assembler's camera: KiCad's own footprint, a 1 mm dot in a 2 mm opening, and no pour in the opening. On the board only: no row in any
    list, and the schematic need not know them. Not drawn circles: the jacks' tapers are drawn copper with a net, and the Gerber file gave the circles, plotted after them, the last one's name (J4's)."""
    import copper
    for k, (x, y) in enumerate(PL.FIDUCIALS):
        seed("fiducial %d" % k)
        fp = load_fp("Fiducial:Fiducial_1mm_Mask2mm")
        fp.SetReference("FID%d" % (k + 1))
        fp.SetValue("mark")
        fp.SetAttributes(fp.GetAttributes() | pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES | pcbnew.FP_BOARD_ONLY)
        fp.Reference().SetLayer(pcbnew.F_Fab)
        board.Add(fp)
        fp.SetPosition(P(x, y))
        assert [round(pcbnew.ToMM(p.GetSize().x), 3) for p in fp.Pads()] == [PL.FID_D], "the library's mark is another one"
        copper.rule_area(board, ["F.Cu"], [(x + PL.FID_KEEP / 2 * math.cos(a * math.pi / 18), y + PL.FID_KEEP / 2 * math.sin(a * math.pi / 18)) for a in range(36)],
                         name="fiducial %d" % (k + 1))


def check_rf_pads(fps):
    """KiCad's own pad positions against the plan's: the RF lines are drawn to the plan's."""
    bad = 0
    for name in RP.PLACE:
        fp = fps[CI.REF[name]]
        at = {p.GetNumber(): B(p.GetPosition()) for p in fp.Pads() if p.GetNumber() and p.GetNumber() != "25"}
        for num in RP.SW_PIN:
            q = RP.pin(name, num)
            if math.dist(at[str(num)], q) > 0.002:
                bad += 1
                print("PAD %s.%d is at %s in KiCad, %s in the plan" % (name, num, at[str(num)], q))
    if bad:
        raise SystemExit("%d RF pads are not where gen/rfplan.py has them" % bad)


def stackup_text():
    """The stack-up as KiCad stores it in (setup ...): without it the Gerber job file tells the factory KiCad's default
    dielectrics, 0.274 mm each (design_reviews, 2026-12-23, Astra 34)."""
    rows = ['(layer "F.SilkS" (type "Top Silk Screen"))', '(layer "F.Paste" (type "Top Solder Paste"))',
            '(layer "F.Mask" (type "Top Solder Mask") (thickness %g))' % stack.MASK]
    for name, kind, t in stack.STACKUP:
        rows.append('(layer "%s" (type "copper") (thickness %g))' % (name, t) if kind == "copper" else
                    '(layer "%s" (type "%s") (thickness %g) (material "FR4") (epsilon_r %g) (loss_tangent 0.02))' % (name, kind, t, stack.ER[kind]))
    rows += ['(layer "B.Mask" (type "Bottom Solder Mask") (thickness %g))' % stack.MASK, '(layer "B.Paste" (type "Bottom Solder Paste"))',
             '(layer "B.SilkS" (type "Bottom Silk Screen"))', '(copper_finish "ENIG")', '(dielectric_constraints yes)']
    return "\t\t(stackup\n" + "".join("\t\t\t%s\n" % r for r in rows) + "\t\t)\n"


def write_stackup(path):
    """Into the saved file: pcbnew's Python has no way to set it."""
    t = open(path, encoding="utf-8").read()
    at = "\n\t(setup\n"
    t = re.sub(r"\n\t\t\(stackup\n.*?\n\t\t\)\n", "\n", t, flags=re.S)      # a board that was loaded brings the one it had
    assert t.count(at) == 1 and "(stackup" not in t
    open(path, "w", encoding="utf-8").write(t.replace(at, at + stackup_text()))


GAP = 0.15                                              # mm between two parts, their pads and bodies; JLCPCB places 0402 at 0.15


def courtyards(fps):
    """Parts nearer each other than GAP, by the box round each one's pads and body (KiCad's courtyards keep 0.25 mm round
    a part, twice what an RF chain can afford; a hole's is its screw's head)."""
    box = {}
    for r, fp in fps.items():
        hole = r.startswith("H")
        b = fp.GetCourtyard(pcbnew.F_CrtYd).BBox() if hole else None
        if b is None:
            for q in list(fp.Pads()) + [g for g in fp.GraphicalItems() if g.GetLayer() == pcbnew.F_Fab and g.GetClass() == "PCB_SHAPE"]:
                e = q.GetBoundingBox()
                e = (e.GetX(), e.GetY(), e.GetRight(), e.GetBottom())
                b = e if b is None else (min(b[0], e[0]), min(b[1], e[1]), max(b[2], e[2]), max(b[3], e[3]))
        else:
            b = (b.GetX(), b.GetY(), b.GetRight(), b.GetBottom())
        box[r] = (*B(pcbnew.VECTOR2I(b[0], b[1])), *B(pcbnew.VECTOR2I(b[2], b[3])))
    rs = sorted(box)
    out = []
    for i, a in enumerate(rs):
        for b in rs[i + 1:]:
            A, C = box[a], box[b]
            gx, gy = max(A[0], C[0]) - min(A[2], C[2]), max(A[1], C[1]) - min(A[3], C[3])
            if b[0] == "H":                             # a screw's head is round, and stands on its own courtyard's radius
                q, r = ((C[0] + C[2]) / 2, (C[1] + C[3]) / 2), (C[2] - C[0]) / 2
                if math.hypot(max(A[0] - q[0], q[0] - A[2], 0), max(A[1] - q[1], q[1] - A[3], 0)) - r >= GAP:
                    continue
            if max(gx, gy) < GAP - 1e-3:
                out.append((a, b, round(gx, 2), round(gy, 2)))
    return out


def dump(fps, path):
    out = {}
    for ref, fp in fps.items():
        cy = fp.GetCourtyard(pcbnew.F_CrtYd)
        bb = cy.BBox() if cy.OutlineCount() else fp.GetBoundingBox(False)
        out[ref] = dict(box=[*B(pcbnew.VECTOR2I(bb.GetX(), bb.GetY())), *B(pcbnew.VECTOR2I(bb.GetRight(), bb.GetBottom()))],
                        pads=[dict(n=p.GetNumber(), net=p.GetNetname(), at=B(p.GetPosition()),
                                   box=[pcbnew.ToMM(p.GetBoundingBox().GetWidth()), pcbnew.ToMM(p.GetBoundingBox().GetHeight())])
                              for p in fp.Pads()])
    json.dump(out, open(path, "w"))


def fill(board):
    board.BuildConnectivity()
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())


def prune(board):
    """The planned vias the router had no use for, and the ends of track that lead nowhere: taken off until none is left.
    Only what KiCad itself finds loose at one end, so nothing that joins two things goes."""
    total = 0
    while True:
        board.BuildConnectivity()
        cn = board.GetConnectivity()
        loose = [t for t in board.GetTracks() if t.GetNetname() != "GND" and cn.TestTrackEndpointDangling(t, False)]
        if not loose:
            return total
        for t in loose:
            board.Remove(t)
        total += len(loose)


def silk_again():
    """Only the silkscreen: the copper and the parts stay as they are in the file."""
    import silk
    t = open(BI.PCB, encoding="utf-8").read()           # taken out of the text: board.Remove() crashes KiCad's Python
    tmp = os.path.join(ROOT, "build", "no_silk.kicad_pcb")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(re.sub(r"\n\t\(gr_\w+\b.*?\n\t\)(?=\n)", lambda m: "" if re.search(r'\(layer "[FB]\.SilkS"', m.group(0)) else m.group(0), t, flags=re.S))
    board = pcbnew.LoadBoard(tmp)
    seed("silk")
    n = len(silk.apply(board, {f.GetReference(): f for f in board.GetFootprints() if not f.GetReference().startswith("FID")}, P, B).problems)
    board.Save(BI.PCB)
    write_stackup(BI.PCB)
    import project
    project.write(BI.HW)
    return 1 if n else 0


def main():
    args = [a for a in sys.argv[1:] if a != "--inside"]
    if "--silk" in args:
        return silk_again()
    pcbnew.KIID.SeedGenerator(2026)
    c = CI.build()
    board = pcbnew.CreateEmptyBoard()
    setup(board)
    outline(board)
    fps, netinfo = place_parts(board, c)
    check_rf_pads(fps)
    os.makedirs(os.path.join(ROOT, "build"), exist_ok=True)
    dump(fps, os.path.join(ROOT, "build", "placement.json"))
    clash = courtyards(fps)
    print("placement: %d footprints; %d pairs nearer than %.2f mm" % (len(fps), len(clash), GAP))
    for a in clash:
        print("   CLOSE %s and %s: %.2f mm in x, %.2f in y" % a)
    failed = 0
    if "--place" not in args:
        import copper
        seed("copper")
        failed = copper.lay(board, fps, c, args)
        fiducials(board)
        seed("pours")
        copper.pours(board)
        fill(board)
        if "--planned" not in args:
            print("pruned: %d loose vias and track ends" % prune(board))
            copper.second_vias(board, fill)
            copper.loosen(board, fill)
            copper.second_vias(board, fill)             # again: a new via holds islands of the inner pours that were dropped for want of one
            failed += copper.heal(board, fill)
            copper.drop_orphans(board)
    import silk
    seed("silk")
    silk.apply(board, fps, P, B)
    tb = board.GetTitleBlock()
    tb.SetTitle(BI.TITLE)
    tb.SetRevision(BI.REV)
    tb.SetDate(BI.DATE)
    board.Save(BI.PCB)
    write_stackup(BI.PCB)
    import project
    project.write(BI.HW)                                # pcbnew's Save writes its own defaults over the project's rules
    print("board: %s" % os.path.relpath(BI.PCB, ROOT))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.stdout.flush()
    rc = main()
    sys.stdout.flush()
    os._exit(rc)                                        # KiCad's Python crashes now and then while it takes itself down
