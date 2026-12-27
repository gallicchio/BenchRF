#!/usr/bin/env python3
"""Does each pad lie on JLCPCB's land for the ordered part by its AREA? mfg/footprint_check.py lays the pads' centres on each other, and a pad that is turned on the spot, or
too small, passes that.

    python3 tools/pad_overlap.py [GERBERS.zip] [--planted]        default: the release

Our pads are the ones in the Gerber file, as they will be made: read from the board file, a custom pad (the corner lands of KiCad's TQFN) shows only its anchor. For every ordered code: JLCPCB's drawing (mfg/jlc_footprint_cache.json) is laid on the footprint as footprint_check.py found it to fit. Then, land by land,
    covered   how much of JLCPCB's land has our copper under it: under COVERED is a fault. A turned or shrunk pad shows here
    over      our copper in area against theirs: outside OVER is a fault
    shared    what the two have in common, of what either has: under SHARED is a fault. A pad larger than theirs covers it turned as well
Their rounded corners are not taken off. LEAST names the packages that may be covered less, with the reason. --planted turns one pad of each kind of package, then shrinks it, and must find each.
The idea is the RACON session's (2026-12-26), the numbers are this board's.
"""
import collections, json, math, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "mfg"), os.path.join(ROOT, "gen")]
try:
    import shapely                                                                                       # noqa: F401
except ImportError:
    other = os.path.expanduser(os.environ.get("BENCHRF_EM") or "~/.local/micromamba/envs/em/bin/python")
    if not os.path.exists(other) or os.path.realpath(other) == os.path.realpath(sys.executable):
        sys.exit("tools/pad_overlap.py needs shapely: name a python that has it in BENCHRF_EM")
    os.execv(other, [other] + sys.argv)
from shapely import union_all
from shapely.affinity import rotate, scale, translate
from shapely.geometry import box
import footprint_check as FC
import plotted as PF
COVERED, OVER, SHARED = 0.60, (0.55, 2.2), 0.45
LEAST = {"L_Abracon_AOTA-B201610_RPi": (0.50, "Raspberry Pi's own land for this coil (0.7 mm wide, JLCPCB draws 1.0), built and working on GPiBridge"),
         "WSON-6-1EP_2x2mm_P0.65mm_EP1x1.6mm": (0.50, "KiCad's land, 0.375 mm long; TI's drawing has 0.45, JLCPCB's 0.6")}
NO_DRAWING = {"C49655028"}                                                                               # a 0402 resistor, on the land of every other one


def rect(x, y, w, h, deg):
    return translate(rotate(box(-w / 2, -h / 2, w / 2, h / 2), deg, origin=(0, 0)), x, y)


def ours(f, flashed, shift):
    """The part's plotted pads in its footprint's own frame, y down."""
    x, y = f["at"][0] + shift[0], shift[1] - f["at"][1]
    turn = f["at"][2] if len(f["at"]) > 2 else 0.0
    out = []
    for num, s in flashed[f["ref"]]:
        s = rotate(translate(s, -x, -y), -turn, origin=(0, 0))                                           # y up here
        out.append((num, scale(s, 1, -1, origin=(0, 0))))
    return out


def plotted_pads(path, fps):
    """{ref: [(number, shape)]} of the top copper, and what takes the board file's coordinates to the plot's."""
    d, out, dx, dy = PF.read(path), collections.defaultdict(list), [], []
    at = {(f["ref"], p["number"]): FC.to_board(p["x"], p["y"], f["at"], f["layer"]) for f in fps for p in f["pads"] if f["ref"][0] in "RC"}
    for t in d["F_Cu"]:
        if t.pad and t.pad[1] is not None:
            out[t.pad[0]].append((t.pad[1], t.shape))
            if t.pad in at:
                c = t.shape.centroid
                dx.append(c.x - at[t.pad][0]); dy.append(c.y + at[t.pad][1])
    assert max(dx) - min(dx) < 0.01 and max(dy) - min(dy) < 0.01, "the zip was not plotted from this board file"
    return out, (sorted(dx)[len(dx) // 2], sorted(dy)[len(dy) // 2])


def look(code, f, pads):
    if code in NO_DRAWING:
        return None
    try:
        lp, _ = FC.land_pattern(code)
    except RuntimeError as e:                                                                            # it has a code and no drawing: make_release.py's READ_BY_HAND
        if "said no" not in str(e):
            raise
        lp = None
    if lp is None or not lp["pads"]:
        return None
    side = f["layer"].startswith("B.")
    if (code, side) not in FC.FITS:
        FC.check(code, [f], [])
    fit = FC.FITS[(code, side)]
    at = FC.placed([(p["x"], p["y"]) for p in lp["pads"]], fit["deg"], f["layer"].startswith("B."))
    copper, rows = union_all([s for _, s in pads]), []
    for p, (x, y) in zip(lp["pads"], at):
        land = rect(x + fit["dx"], y + fit["dy"], p["w"], p["h"], fit["deg"] + p["rot"])
        mine = [s for _, s in pads if s.intersection(land).area > 0.2 * min(s.area, land.area)]
        both = union_all(mine + [land])
        rows.append((land.intersection(copper).area / land.area, union_all(mine).area / land.area if mine else 0.0, p["number"], land.intersection(copper).area / both.area))
    return rows


def faults(name, rows):
    out, (lo, hi), least = [], OVER, LEAST.get(name, (COVERED, ""))[0]
    for cov, over, num, shared in rows:
        if cov < least:
            out.append("land %s: only %.0f %% of it has copper" % (num, 100 * cov))
        elif not lo <= over <= hi:
            out.append("land %s: our copper there is %.2f of its area" % (num, over))
        elif shared < SHARED:
            out.append("land %s: only %.0f %% of the two are common to both: turned?" % (num, 100 * shared))
    return out


def main(argv):
    planted = "--planted" in argv
    path = next((a for a in argv if not a.startswith("-")), os.path.join(PF.RELEASE, "BenchRF_gerbers.zip"))
    import circuit
    codes = {r: i.type.lcsc for r, i in circuit.build().parts.items() if not i.dnp and i.type.lcsc}
    fps, _ = FC.read_board(os.path.join(ROOT, "hardware", "BenchRF.kicad_pcb"))
    flashed, shift = plotted_pads(path, fps)
    kinds = {}
    for f in fps:
        if codes.get(f["ref"]) and f["pads"] and not f["ref"].startswith("J") or f["ref"] in ("J51", "J52"):
            kinds.setdefault((codes[f["ref"]], f["short"]), f)
    bad, none, found, tried, worst = [], [], 0, 0, []
    for (code, short), f in sorted(kinds.items()):
        pads = ours(f, flashed, shift)
        rows = look(code, f, pads)
        if rows is None:
            none.append("%s %s" % (code, short)); continue
        worst.append((min(r[0] for r in rows), min(r[1] for r in rows), max(r[1] for r in rows), min(r[3] for r in rows), code, short))
        bad += ["%s %s (%s): %s" % (code, short, f["ref"], x) for x in faults(short, rows)]
        if planted and not faults(short, rows):
            k = max(range(len(pads)), key=lambda i: max(pads[i][1].bounds[2] - pads[i][1].bounds[0], pads[i][1].bounds[3] - pads[i][1].bounds[1]) ** 2 / pads[i][1].area)
            c = pads[k][1].centroid
            b = pads[k][1].bounds
            slim = max(b[2] - b[0], b[3] - b[1]) / min(b[2] - b[0], b[3] - b[1])
            for what, s in (("turned", rotate(pads[k][1], 90, origin=c)), ("shrunk", rect(c.x, c.y, (b[2] - b[0]) * 0.5, (b[3] - b[1]) * 0.5, 0))):
                if what == "turned" and slim < 1.7:                                                        # nearly square: turned, it is the same pad
                    continue
                tried += 1
                hit = bool(faults(short, look(code, f, pads[:k] + [(pads[k][0], s)] + pads[k + 1:])))
                found += hit
                if not hit:
                    print("NOT FOUND: pad %s of %s %s" % (pads[k][0], short, what))
    if planted:
        print("%d pads turned or shrunk, %d found" % (tried, found))
        return 0 if found == tried and tried else 1
    for w in sorted(worst):
        print("  covered %3.0f %% at least, our copper %.2f to %.2f of theirs, shared %.2f   %s %s" % (100 * w[0], *w[1:]))
    print("\n".join("  FAULT " + b for b in bad))
    print("pads by area: %d codes looked at, the least shared %.2f; %d without a drawing (%s), %d faults" % (len(worst), min(w[3] for w in worst), len(none), ", ".join(none) or "-", len(bad)))
    return 1 if bad or not worst else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
