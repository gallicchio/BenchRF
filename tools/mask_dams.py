#!/usr/bin/env python3
"""The solder mask in the plotted files: the strip between two openings, and how near an opening comes to other copper.

    python3 tools/mask_dams.py [GERBER FOLDER or ZIP] [--web 0.10] [--bare 0.09] [-v]      default: the zip in mfg/release_jacks_by_hand
    python3 tools/mask_dams.py --planted                                                    each rule against a planted fault

JLCPCB keeps a strip of mask ("dam", "web") only where it is wide enough: 0.10 mm in green, 0.13 mm in black or white, on 1 oz.  A
narrower one it takes away, and the two pads stand in one opening with nothing to hold the solder apart.  And it asks 0.09 mm from an
opening to the next track, or the track may be bared.  (Its capabilities page and its page on solder mask, as read for BenchPower on
2026-12-26; ai-pcb-design, guide/manufacturing, "Measure the mask dam".)  KiCad's rule check sees neither here: the board sets no
least width.  The limit for the web follows the colour in FABRICATION_NOTES.txt beside the gerbers.

An opening's nets are those of the copper it bares, from the net names in the copper plots.  Faults: a web under the limit between
openings of different nets; copper of another net nearer than the limit to an opening; one opening over two nets, unless the copper
itself joins them; no opening or no copper read.  Nothing here reads the board file.  The Gerber reader is BenchPower's
(tools/plotted.py there), the file ECP5-white-rabbit's, both of 2026-12-26.  mfg/make_release.py runs it on what goes to JLCPCB.
"""
import collections, glob, math, os, re, sys, zipfile
try:
    import numpy as np, shapely
except ImportError:                                                          # KiCad's python need not have shapely
    other = os.path.expanduser(os.environ.get("BENCHRF_EM") or "~/.local/micromamba/envs/em/bin/python")
    if not os.path.exists(other) or os.path.realpath(other) == os.path.realpath(sys.executable):
        sys.exit("tools/mask_dams.py needs numpy and shapely: name a python that has them in BENCHRF_EM")
    os.execv(other, [other] + sys.argv)
from shapely.geometry import LineString, Point, Polygon, box
from shapely.affinity import rotate, translate
from shapely.strtree import STRtree
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = {"green": 0.10, "black": 0.13, "white": 0.13}                          # another colour: the wider one, until somebody has asked
BARE, LOOK, Q = 0.09, 0.30, 16                                               # LOOK: how far a neighbour is looked for; Q: chords in a quarter circle
Thing = collections.namedtuple("Thing", "shape net pad kind")


# ---- the plotted files -----------------------------------------------------------------------------------------------
def macro(body, args):
    """An aperture macro's shape: circles, polygons, lines and rectangles by their corners, which is all that KiCad writes."""
    out = []
    val = lambda t: sum(float(args[int(u[1:]) - 1]) if u[0] == "$" else float(u) for u in t.split("+"))      # noqa: E731
    for prim in body:
        f = prim.split(",")
        if f[0].startswith("0 "):
            continue
        v = [val(x) for x in f]
        if v[0] == 1:
            s = Point(v[3], v[4]).buffer(v[2] / 2, Q); turn = v[5] if len(v) > 5 else 0
        elif v[0] == 4:
            n = int(v[2]); s = Polygon([(v[3 + 2 * i], v[4 + 2 * i]) for i in range(n + 1)]); turn = v[5 + 2 * n]
        elif v[0] == 20:
            a, b = (v[3], v[4]), (v[5], v[6])
            s = LineString([a, b]).buffer(v[2] / 2, cap_style="flat") if a != b and v[2] else Polygon(); turn = v[7]
        else:
            raise ValueError("macro primitive %s" % prim)
        assert v[1] == 1, "a macro that takes away"
        out.append(rotate(s, turn, origin=(0, 0)) if turn else s)
    return shapely.union_all([s if s.is_valid else s.buffer(0) for s in out])


def gerber(text):
    """[(dark, Thing)] of one Gerber file, mm."""
    macros, tools, out = {}, {}, []
    text = re.sub(r"%AM([^*]+)\*(.*?)%", lambda m: macros.__setitem__(m[1], [p.strip() for p in m[2].replace("\n", "").split("*") if p.strip()]) or "", text, flags=re.S)
    assert "%FSLAX46Y46*%" in text and "%MOMM*%" in text, "another number format"
    x = y = 0.0
    tool, dark, mode, region, net, pad, ring, fresh = None, True, 1, None, "", None, [], None

    def add(shape, kind):
        if not shape.is_empty:
            out.append((dark, Thing(shape, net, pad, kind)))
    for m in re.finditer(r"%([^%]*)%|([^*%\n]+)\*", text):
        if m[1] is not None:
            for c in [c for c in m[1].replace("\n", "").split("*") if c]:
                if c.startswith("ADD"):
                    k = re.fullmatch(r"ADD(\d+)([A-Za-z_]\w*),?(.*)", c)
                    a = [float(v) for v in k[3].split("X") if v]
                    if k[2] == "C":
                        s = Point(0, 0).buffer(a[0] / 2, Q); assert len(a) == 1
                    elif k[2] == "R":
                        s = box(-a[0] / 2, -a[1] / 2, a[0] / 2, a[1] / 2)
                    elif k[2] == "O":
                        w, h = a[:2]; r = min(w, h) / 2
                        s = LineString([(-(w / 2 - r), -(h / 2 - r)), (w / 2 - r, h / 2 - r)]).buffer(r, Q) if w != h else Point(0, 0).buffer(r, Q)
                    else:
                        s = macro(macros[k[2]], k[3].split("X"))
                    tools[int(k[1])] = (k[2], a[0] if a else 0, s)
                elif c.startswith("TO.N,"):
                    net = c[5:].replace("\\u002C", ",")
                elif c.startswith("TO.P,"):
                    pad = tuple(c[5:].split(",")[:2])
                elif c.startswith("TO.C,"):
                    pad = (c[5:], None)
                elif c.startswith("TD"):
                    if c == "TD":
                        net, pad = "", None
                elif c in ("LPD", "LPC"):
                    dark = c == "LPD"
                elif not c.startswith(("TF", "TA", "FS", "MO")):
                    raise ValueError(c)
            continue
        c = m[2]
        if c.startswith("G04"):
            continue
        g = re.fullmatch(r"(?:G(0?[123]))?(?:X(-?\d+))?(?:Y(-?\d+))?(?:I(-?\d+))?(?:J(-?\d+))?(?:D(0?\d+))?", c)
        if c == "G36":
            region, ring = [], []; continue
        if c == "G37":
            if len(ring) > 2:
                region.append(ring)
            for r in region:
                p = Polygon(r); s = p if p.is_valid else p.buffer(0)
                a = np.array(r); raw = abs(np.sum(a[:, 0] * np.roll(a[:, 1], -1) - np.roll(a[:, 0], -1) * a[:, 1])) / 2
                assert abs(s.area - raw) < 1e-3 + 1e-5 * raw, "a region of %.4f mm2 was read as %.4f" % (raw, s.area)
                add(s, "region")
            region, ring = None, []; continue
        if c in ("G75", "M02"):
            continue
        if c.startswith("D") and int(c[1:]) >= 10:
            tool = tools[int(c[1:])]; continue
        assert g, c
        if g[1]:
            mode = int(g[1])
        if not (g[2] or g[3] or g[6]):
            continue
        nx, ny = float(g[2]) / 1e6 if g[2] else x, float(g[3]) / 1e6 if g[3] else y
        d = int(g[6]) if g[6] else 1
        if d == 1:
            pts = [(nx, ny)]
            if mode in (2, 3):
                cx, cy = x + float(g[4] or 0) / 1e6, y + float(g[5] or 0) / 1e6
                r, a0, a1 = math.hypot(x - cx, y - cy), math.atan2(y - cy, x - cx), math.atan2(ny - cy, nx - cx)
                if mode == 2 and a1 >= a0 - 1e-9:
                    a1 -= 2 * math.pi
                if mode == 3 and a1 <= a0 + 1e-9:
                    a1 += 2 * math.pi
                n = max(2, int(abs(a1 - a0) * 4 * Q / (2 * math.pi)))
                pts = [(cx + r * math.cos(a0 + (a1 - a0) * i / n), cy + r * math.sin(a0 + (a1 - a0) * i / n)) for i in range(1, n)] + pts
            if region is not None:
                ring += pts
            else:
                assert tool[0] == "C", "a stroke with a %s" % tool[0]
                add(LineString([(x, y)] + pts).buffer(tool[1] / 2, Q) if (nx, ny) != (x, y) or len(pts) > 1 else Point(x, y).buffer(tool[1] / 2, Q), "stroke")
        elif d == 2:
            if region is not None:
                if len(ring) > 2:
                    region.append(ring)
                ring = [(nx, ny)]
        elif d == 3:
            add(translate(tool[2], nx, ny), "flash")
        x, y = nx, ny
    return out


# ---- the two distances -----------------------------------------------------------------------------------------------
def read(src):
    """{"top": (openings, copper), "bottom": ...} from a folder or a zip of plots, and the mask's colour."""
    if os.path.isdir(src):
        files = {os.path.basename(p): open(p, encoding="utf-8").read() for p in glob.glob(os.path.join(src, "*.g*"))}
        notes = [os.path.join(src, "..", "FABRICATION_NOTES.txt")]
    else:
        z = zipfile.ZipFile(src)
        files = {n.split("/")[-1]: z.read(n).decode() for n in z.namelist() if re.search(r"\.g\w+$", n)}
        notes = [os.path.join(os.path.dirname(os.path.abspath(src)), "FABRICATION_NOTES.txt")]
    out = {}
    for side, s in (("top", "F"), ("bottom", "B")):
        both = []
        for layer in ("Mask", "Cu"):
            name = [n for n in files if re.search(r"-%s_%s\.g\w+$" % (s, layer), n)]
            if len(name) != 1:
                raise SystemExit("mask_dams: FAIL: %d plots of %s_%s in %s" % (len(name), s, layer, src))
            things = gerber(files[name[0]])
            if not all(dark for dark, _ in things):
                raise SystemExit("mask_dams: FAIL: %s has something plotted in clear, which is not read" % name[0])
            both.append([t for _, t in things])
        out[side] = both
    m = [re.search(r"PCB Color \.+\s+(\w+)", open(n, encoding="utf-8").read()) for n in notes if os.path.exists(n)]
    return out, (m[0][1].lower() if m and m[0] else "green")


def side_of(mask, copper, web, bare):
    """(faults, webs, nears) of one side.  webs, nears: (mm, who, who, x, y), the narrowest first."""
    faults, webs, nears = [], [], []
    cu = []
    for i, t in enumerate(copper):                                           # copper without a net of its own is its own net
        own = t.net if t.net not in ("", "N/C") else "(no net %d)" % i
        cu.append((t.shape, own, "%s.%s" % t.pad if t.pad and t.pad[1] else "track or pour"))
    if not mask or not cu:
        return ["nothing to measure: %d openings, %d pieces of copper" % (len(mask), len(cu))], [], []
    whole = list(shapely.get_parts(shapely.union_all([t.shape for t in mask])))
    ct, tree = STRtree([c[0] for c in cu]), STRtree(whole)
    nets, name = [], []
    for o in whole:
        under = [cu[j] for j in ct.query(o, predicate="intersects") if cu[j][0].intersection(o).area > 1e-5]
        nets.append({u[1] for u in under})
        name.append(", ".join(sorted({"%s %s" % (u[2], u[1]) for u in under if u[2] != "track or pour"})[:3]) or "opening without a pad")
    for i, o in enumerate(whole):
        c = o.representative_point()
        near = [cu[j] for j in ct.query(o.buffer(LOOK), predicate="intersects")]
        real = {n for n in nets[i]}
        if len(real) > 1:
            joined = shapely.get_parts(shapely.union_all([q[0] for q in near if q[1] in real]))
            if sum(1 for p in joined if p.intersection(o).area > 1e-5) > 1:
                faults.append("one opening bares %d nets: %s at (%.2f, %.2f)" % (len(real), name[i], c.x, c.y))
        for shape, net, pad in near:
            if net not in nets[i]:
                d = o.distance(shape)
                if d < LOOK:
                    nears.append((d, name[i], "%s %s" % (pad, net), c.x, c.y))
        for j in tree.query(o.buffer(LOOK), predicate="intersects"):
            if j > i and (not nets[i] or not nets[j] or nets[i] != nets[j]):
                d = o.distance(whole[j])
                if d < LOOK:
                    webs.append((d, name[i], name[j], c.x, c.y))
    webs.sort()
    nears.sort()
    faults += ["a web of %.3f mm (limit %.2f): %s | %s at (%.2f, %.2f)" % (r[0], web, *r[1:]) for r in webs if r[0] < web - 1e-4]
    faults += ["copper %.3f mm from an opening (limit %.2f): %s | %s at (%.2f, %.2f)" % (r[0], bare, *r[1:]) for r in nears if r[0] < bare - 1e-4]
    return faults, webs, nears


def measure(d, web, bare):
    return {side: side_of(*d[side], web, bare) for side in d}


def report(r, verbose=False):
    n = 0
    for side, (faults, webs, nears) in r.items():
        for f in faults if verbose else faults[:12]:
            print("FAIL %s: %s" % (side, f))
        if len(faults) > 12 and not verbose:
            print("     ... and %d more (-v)" % (len(faults) - 12))
        n += len(faults)
        for what, rows in (("web between two openings", webs), ("copper beside an opening", nears)):
            seen = set()
            for w in rows:                                                   # the narrowest, a line for each pair of parts
                key = frozenset(x.split(".")[0] for x in w[1:3])
                if key not in seen and len(seen) < (12 if verbose else 3):
                    seen.add(key)
                    print("  %-6s %s %.3f mm: %s | %s at (%.2f, %.2f)" % (side, what, *w))
    least = [min((x[k][0][0] for x in r.values() if x[k]), default=None) for k in (1, 2)]
    return n, least


def planted(d, web, bare):
    """Every rule against a fault put into the plotted data as read."""
    base = measure(d, web, bare)
    known = {s: set(base[s][0]) for s in base}
    m, cu = d["top"]
    webs = [w for w in base["top"][1] if w[0] >= web]
    nears = [w for w in base["top"][2] if w[0] >= bare and "track or pour" in w[2]]
    if not webs or not nears:
        print("mask_dams: FAIL: nothing on the board to plant a fault at")
        return 1

    def grown(at, by):
        return [t._replace(shape=t.shape.buffer(by, join_style=2)) if t.shape.contains(Point(at[3], at[4])) else t for t in m]
    a, b = webs[0], nears[0]
    two = [t for t in m if t.shape.distance(Point(a[3], a[4])) < 1.0]
    trials = [("an opening grown until its web is under the limit", dict(d, top=(grown(a, a[0] - web + 0.01), cu)), "a web of"),
              ("an opening grown towards a track", dict(d, top=(grown(b, b[0] - bare + 0.01), cu)), "from an opening"),
              ("one opening over two pads", dict(d, top=(m + [two[0]._replace(shape=shapely.union_all([t.shape for t in two]).convex_hull)], cu)), "one opening bares"),
              ("a mask layer with nothing on it", dict(d, top=([], cu)), "nothing to measure")]
    bad = 0
    for what, dd, word in trials:
        new = [f for s, (fs, _, _) in measure(dd, web, bare).items() for f in fs if f not in known[s] and word in f]
        bad += not new
        print("%s  %s: %s" % ("found " if new else "MISSED", what, new[0] if new else ""))
    print("mask_dams: %d of %d planted faults found" % (len(trials) - bad, len(trials)))
    return 1 if bad else 0


def main(argv):
    def opt(name, default):
        return float(argv[argv.index(name) + 1]) if name in argv else default
    src = next((a for i, a in enumerate(argv) if not a.startswith("-") and argv[i - 1] not in ("--web", "--bare")), None)
    if src is None:
        zips = glob.glob(os.path.join(ROOT, "mfg", "release_jacks_by_hand", "*_gerbers.zip"))
        if len(zips) != 1:
            sys.exit("mask_dams: FAIL: %d files named *_gerbers.zip in mfg/release_jacks_by_hand, not one: name the folder or the zip" % len(zips))
        src = zips[0]
    d, colour = read(src)
    web, bare = opt("--web", WEB.get(colour, 0.13)), opt("--bare", BARE)
    if "--planted" in argv:
        return planted(d, web, bare)
    n, least = report(measure(d, web, bare), "-v" in argv)
    say = ["%.3f mm" % x if x is not None else "none within %.1f mm" % LOOK for x in least]
    print("mask_dams: %s: %s mask, %d and %d openings; narrowest web between different nets %s (limit %.2f), nearest other copper to an opening %s (limit %.2f); %d faults"
          % ("FAIL" if n else "ok", colour, len(d["top"][0]), len(d["bottom"][0]), say[0], web, say[1], bare, n))
    return 1 if n else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
