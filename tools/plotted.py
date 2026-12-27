#!/usr/bin/env python3
"""The order's Gerber and drill files as an electrical tester sees them, against the circuit: no KiCad and no board file in between.

    python3 tools/plotted.py [GERBERS.zip] [--planted]      needs numpy and shapely; default: the zip in mfg/release_jacks_by_hand; a minute

The copper of each layer is put together from the plotted flashes, strokes and regions, and the layers are joined by the plated holes. Then:

    nets        every pad of the circuit (gen/circuit.py) is plotted, all pads of a net hang together, and no two nets do; the net name that the file writes
                beside each piece of copper is the true one
    necks       the same with every layer's copper 0.05 mm smaller from all sides: a net that falls apart hung on a neck under 0.10 mm
    gaps        between two nets on a layer 0.095 mm at least (JLCPCB makes 0.09)
    holes       from a plated hole's wall to another net's copper 0.20 mm on every layer; from an unplated one's to any copper 0.20 mm, and
                0.50 mm where an M3 screw goes in
    rings       copper round every plated hole on both outsides: 0.07 mm at least
    edge        copper 0.29 mm from the outline, but for the lands of the edge jacks, which run to it
    mask        every pad is open on its side; 0.10 mm of mask between two nets' openings: of a narrower web JLCPCB makes one opening ("will automatically remove
                the solder mask dams", its page on solder mask; the limit is on its capabilities page, both read 2026-12-26); no opening bares two nets; and from
                an opening to another net's copper under the mask 0.09 mm (the same capabilities page)
    paste       every pad that takes a surface part has paste, all paste lies on a pad's copper, and none on a land for the hand (BY_HAND)
    parts       the placement list, the list for the hand and the plotted pads name the same parts
    balance     the share of copper, layer against its partner through the board's middle, and by quarters (limits ours: 25 and 40 points)
    classes     every net class pattern of the project binds a net
    marks       the assembler's marks of gen/place.py: a 1 mm dot in a 2 mm opening that bares nothing else, 5 mm from the edges, not in a line
    shell       under the USB socket's steel shell no copper but ground, unless silkscreen ink lies over it: mask alone is paint
    loose       no place of an outer ground pour farther than 4.6 mm from a ground hole, nor than 3.0 mm within 2 mm of an RF line: a patch that is held only
                farther off rings in the band (a disc held at 4.6 mm all round at 12 GHz, an open edge at a quarter wave, 7.9 GHz: estimates)

Gates 15, 16, 20, 30, 34 and 35 of ai-pcb-design's guide/verification/gates.md. --planted puts faults into the plotted data and fails if one is not found.
The tool is BenchPower's (2026-12-26), with this board's exceptions named: EDGE_OK, PASTE_OVER, BARE_PADS.
"""
import collections, csv, fnmatch, io, json, math, os, re, sys, zipfile
try:
    import numpy as np, shapely
except ImportError:                                                          # the build's python need not have shapely: $BENCHRF_EM or the usual place
    other = os.path.expanduser(os.environ.get("BENCHRF_EM") or "~/.local/micromamba/envs/em/bin/python")
    if not os.path.exists(other) or os.path.realpath(other) == os.path.realpath(sys.executable):
        sys.exit("tools/plotted.py needs numpy and shapely: name a python that has them in BENCHRF_EM")
    os.execv(other, [other] + sys.argv)
from shapely.geometry import LineString, Point, Polygon, box
from shapely.affinity import rotate, translate
from shapely.strtree import STRtree
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "gen"))
RELEASE = os.path.join(ROOT, "mfg", "release_jacks_by_hand")
LAYERS = ["F_Cu", "In1_Cu", "In2_Cu", "In3_Cu", "In4_Cu", "B_Cu"]
NECK, GAP, HOLE, RING, EDGE, WEB, BARE = 0.10, 0.095, 0.20, 0.07, 0.29, 0.10, 0.09
Q = 16                                                                       # chords in a quarter circle
EDGE_OK = re.compile(r"J([1-8]|1[1-4]|2[1-8]|3[12]|4[12])$")                 # the 132322's lands run to the edge, where its slot takes the board
PASTE_OVER = {"D41": 0.10, "D42": 0.10}                                      # Nexperia's paste is a dot wider than its land (PESD5V0R1BSF, figure 14)
BARE_PADS = re.compile(r"(TP|FID)\d+$")                                      # test pads and the assembler's marks: no part, no paste
Thing = collections.namedtuple("Thing", "shape net pad kind")                # kind: flash, stroke, region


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
                    net = c[5:]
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


def drill(text):
    """[hole's shape] of an Excellon file, mm; a slot (G85) too."""
    size, t, out = {}, None, []
    for line in text.splitlines():
        k = re.fullmatch(r"T(\d+)C([\d.]+)", line)
        if k:
            size[k[1]] = float(k[2]); continue
        k = re.fullmatch(r"T(\d+)", line)
        if k:
            t = size.get(k[1]); continue
        k = re.fullmatch(r"X(-?[\d.]+)Y(-?[\d.]+)(?:G85X(-?[\d.]+)Y(-?[\d.]+))?", line)
        if k:
            a = (float(k[1]), float(k[2]))
            out.append((LineString([a, (float(k[3]), float(k[4]))]) if k[3] else Point(a)).buffer(t / 2, Q))
        else:
            assert re.match(r"M48|M30|;|FMAT|METRIC|%|G90|G05|T0", line), line
    return out


def inked(things):
    """The same layer without its clear shapes: each is taken from what was drawn before it."""
    clear = [(i, t.shape) for i, (dark, t) in enumerate(things) if not dark]
    if not clear:
        return things
    tree, out = STRtree([s for _, s in clear]), []
    for i, (dark, t) in enumerate(things):
        if dark:
            cut = [clear[k][1] for k in tree.query(t.shape, predicate="intersects") if clear[k][0] > i]
            s = t.shape.difference(shapely.union_all(cut)) if cut else t.shape
            if not s.is_empty:
                out.append((True, t._replace(shape=s)))
    return out


def read(path):
    z = zipfile.ZipFile(path)
    t = {n.split("-", 1)[1]: z.read(n).decode() for n in z.namelist() if n.startswith("BenchRF-") and n.endswith((".gbr", ".drl"))}
    d = {n: gerber(t[n + ".gbr"]) for n in LAYERS + ["F_Mask", "B_Mask", "F_Paste", "B_Paste", "Edge_Cuts", "F_Silkscreen"]}
    d["F_Silkscreen"] = inked(d["F_Silkscreen"])                             # KiCad takes the mask's openings out of the ink in clear
    assert all(dark for things in d.values() for dark, _ in things), "something is plotted in clear"
    d = {n: [s for _, s in v] for n, v in d.items()}
    d["PTH"], d["NPTH"] = drill(t["PTH.drl"]), drill(t["NPTH.drl"])
    return d


# ---- the tester ------------------------------------------------------------------------------------------------------
def tiles(shape, most=250):
    """A shape cut into squares of few corners: a pour of 300,000 corners is slow to ask 3,800 times."""
    if shapely.get_num_coordinates(shape) <= most:
        return [shape]
    x0, y0, x1, y1 = shape.bounds
    halves = [(x0, y0, (x0 + x1) / 2, y1), ((x0 + x1) / 2, y0, x1, y1)] if x1 - x0 > y1 - y0 else [(x0, y0, x1, (y0 + y1) / 2), (x0, (y0 + y1) / 2, x1, y1)]
    return [t for h in halves for q in shapely.get_parts(shape.intersection(box(*h))) if q.area > 0 for t in tiles(q, most)]


class Near:
    """Shapes, to be asked for what of them lies round a place."""
    def __init__(self, shapes):
        self.shapes = np.array(shapes, dtype=object); self.tree = STRtree(self.shapes)

    def at(self, shape):
        return shapely.union_all(self.shapes[self.tree.query(shape, predicate="intersects")])


class Joined:
    """The pieces of copper on each layer, joined by the plated holes."""
    def __init__(self, d, less=0.0):
        self.pieces, self.tile, self.owner, self.trees, self.first, at = {}, {}, {}, {}, {}, 0
        for l in LAYERS:
            g = shapely.union_all([t.shape for t in d[l]])
            if less:
                g = g.buffer(-less, Q // 2)
            self.pieces[l] = np.array([p for p in shapely.get_parts(g) if p.area > 1e-6], dtype=object)
            cut = [(t, k) for k, p in enumerate(self.pieces[l]) for t in tiles(p)]
            self.tile[l], self.owner[l] = np.array([t for t, _ in cut], dtype=object), [k for _, k in cut]
            assert abs(sum(t.area for t in self.tile[l]) - sum(p.area for p in self.pieces[l])) < 0.01
            self.trees[l], self.first[l] = STRtree(self.tile[l]), at
            at += len(self.pieces[l])
        self.up = list(range(at + len(d["PTH"])))
        self.at = at
        grown = [h.buffer(0.002, Q) for h in d["PTH"]]
        for l in LAYERS:
            hole, piece = self.trees[l].query(np.array(grown, dtype=object), predicate="intersects")
            for h, p in zip(hole, piece):
                self.join(at + int(h), self.first[l] + self.owner[l][p])

    def find(self, k):
        while self.up[k] != k:
            self.up[k] = self.up[self.up[k]]; k = self.up[k]
        return k

    def join(self, a, b):
        self.up[self.find(a)] = self.find(b)

    def of(self, layer, shape):
        """The groups that a shape touches on a layer."""
        return {self.group(layer, k) for k in self.trees[layer].query(shape, predicate="intersects")}

    def group(self, layer, k):
        """The group of a tile."""
        return self.find(self.first[layer] + self.owner[layer][k])


def circuit():
    import circuit as made
    c = made.build()
    return {(r, str(p)): n for r, i in c.parts.items() for p, n in i.net.items()}, {n for i in c.parts.values() for n in i.net.values() if n}


def where(s):
    p = s.representative_point()
    return "(%.2f, %.2f)" % (p.x, p.y)


def labels(d, j, named, real):
    """The net names that KiCad writes beside the copper: a fab's software reads them too. The first marks, drawn circles, were called J4's pad."""
    out = []
    for l in LAYERS:
        said = [t for t in d[l] if t.net in real]
        i, k = j.trees[l].query(np.array([t.shape.representative_point() for t in said], dtype=object), predicate="intersects")
        for a, b in zip(i, k):
            true = named.get(j.group(l, b))
            if true != said[a].net:
                out.append("copper at %s on %s is called %s in the file and %s" % (where(said[a].shape), l, said[a].net, "is " + true if true else "hangs on no pad of it"))
    return out


def nets(d, want, less=0.0, joined=None):
    """[faults], {group: net}: what an electrical tester with a needle on every pad would say."""
    j = joined or Joined(d, less)
    at, out, seen = collections.defaultdict(lambda: collections.defaultdict(list)), [], set()
    for l in LAYERS:
        for t in d[l]:
            if t.pad and t.pad[1] is not None:
                seen.add(t.pad)
                got = j.of(l, t.shape.buffer(-less) if less else t.shape)
                if not got:
                    if not less:
                        out.append("%s.%s has no copper on %s" % (*t.pad, l))
                    continue
                if t.pad in want and want[t.pad]:
                    for g in got:
                        at[want[t.pad]][g].append("%s.%s" % t.pad)
    named = {}
    for pad in sorted(set(want) - seen):
        if want[pad]:
            out.append("%s.%s, on %s, is not plotted" % (*pad, want[pad]))
    for n in sorted(at):
        groups = sorted(at[n].items(), key=lambda kv: -len(kv[1]))
        if len(groups) > 1:
            out.append("%s is in %d pieces: %s hang apart from the rest" % (n, len(groups), ", ".join(sorted(set(groups[1][1]))[:4])))
        for g, pads in groups:
            if g in named and named[g] != n:
                out.append("%s and %s are joined (at %s)" % (named[g], n, pads[0]))
            named.setdefault(g, n)
    if not less:
        out += labels(d, j, named, {n for n in want.values() if n})
    return sorted(set(out)), named, j


def gaps(j, limit):
    out, least = [], (9.0, "")
    for l in LAYERS:
        P = j.tile[l]
        a, b = j.trees[l].query(P, predicate="dwithin", distance=0.13)
        for i, k in zip(a, b):
            if i < k and j.group(l, i) != j.group(l, k):
                s = shapely.distance(P[i], P[k])
                p = shapely.shortest_line(P[i], P[k])
                least = min(least, (s, "%s at %s" % (l, where(p))))
                if s < limit:
                    out.append("%.3f mm on %s at %s" % (s, l, where(p)))
    return out, least


def holes(d, j, named):
    out, least = [], {}
    for kind in ("PTH", "NPTH"):
        for l in LAYERS:
            hits, piece = j.trees[l].query(np.array(d[kind], dtype=object), predicate="dwithin", distance=0.6)
            for h, k in zip(hits, piece):
                if kind == "PTH" and j.find(j.at + int(h)) == j.group(l, k):
                    continue
                s = shapely.distance(d[kind][h], j.tile[l][k])
                b = d[kind][h].bounds; w = min(b[2] - b[0], b[3] - b[1])
                key = "unplated" if kind == "NPTH" else "plated, to 0.3 mm" if w < 0.31 else "plated, larger"
                least[key] = min(least.get(key, (9, "")), (s, "%s at %s" % (l, where(d[kind][h]))))
                if s < (0.5 if w > 3 else HOLE) - 0.002:
                    out.append("%s hole %s: %.3f mm to other copper on %s" % (kind, where(d[kind][h]), s, l))
    return out, least


def rings(d):
    out, least = [], (9.0, "")
    for l in ("F_Cu", "B_Cu"):
        flat = Near([t.shape for t in d[l] if t.kind == "flash"])
        for h in d["PTH"]:
            g = flat.at(h)
            s = shapely.distance(h, g.boundary) if g.covers(h) else 0.0
            least = min(least, (s, "%s at %s" % (l, where(h))))
            if s < RING:
                out.append("%s, hole %s: %.3f mm" % (l, where(h), s))
    return out, least


def edge(d, j):
    line = shapely.union_all([t.shape.boundary if t.kind == "region" else t.shape for t in d["Edge_Cuts"]])
    outer = shapely.convex_hull(line)
    outer = outer.buffer(-min(t.shape.bounds[2] - t.shape.bounds[0] for t in d["Edge_Cuts"]) / 2)      # a rectangle with round corners; the middle of the line is the edge
    lands = {l: shapely.union_all([t.shape.buffer(0.35) for t in d[l] if t.pad and EDGE_OK.match(t.pad[0])]) for l in LAYERS}
    left = [(l, p.difference(lands[l])) for l in LAYERS for p in j.pieces[l] if shapely.distance(outer.boundary, p) < 2 * EDGE]
    s = min((shapely.distance(outer.boundary, p) for _, p in left if not p.is_empty), default=9.0)
    over = [l for l in LAYERS for p in j.pieces[l] if not outer.buffer(0.001).covers(p)]
    return (["copper %.3f mm from the edge" % s] if s < EDGE else []) + ["copper past the edge on %s" % l for l in sorted(set(over))], s, outer


def mask(d, j, want):
    out, n, least, close, narrow = [], 0, (9.0, ""), (9.0, ""), collections.defaultdict(list)
    leads = STRtree([h for h in d["PTH"] if h.area > math.pi * 0.151 ** 2])      # all parts stand on the top: below, a pad is open where a lead comes through or a jack's leg lies; a heat pad's far side stays covered
    for l, m in (("F_Cu", "F_Mask"), ("B_Cu", "B_Mask")):
        parts = shapely.get_parts(shapely.union_all([t.shape for t in d[m]])); open_ = Near(parts)
        who = Near([t.shape for t in d[m]])
        ref = lambda o: next((d[m][k].pad[0] for k in who.tree.query(o, predicate="intersects") if d[m][k].pad), "?")      # noqa: E731, B023
        by = collections.defaultdict(list)
        for t in d[l]:
            if t.pad and t.pad[1] is not None and t.kind == "flash":
                by[t.pad].append(t.shape)
        for pad, shapes in by.items():
            g = shapely.union_all(shapes)
            if l == "B_Cu" and not EDGE_OK.match(pad[0]) and not len(leads.query(g, predicate="intersects")):
                continue
            n += 1
            c = min(q.intersection(open_.at(q)).area / q.area for q in shapely.get_parts(g))       # a pad number may have several lands: the worst
            if c < 0.5 and want.get(pad) is not None:
                out.append("%s.%s on %s is open over only %.0f %%" % (*pad, l, 100 * c))
        bares = []
        for o in parts:
            groups = {j.group(l, k) for k in j.trees[l].query(o, predicate="intersects") if j.tile[l][k].intersection(o).area > 1e-4}
            bares.append(groups)
            if len(groups) > 1:
                out.append("one opening bares %d nets at %s on %s, %s" % (len(groups), where(o), l, ref(o)))
        a, b = open_.tree.query(parts, predicate="dwithin", distance=0.2)
        for i, k in zip(a, b):
            if i < k and bares[i] and bares[k] and bares[i] != bares[k]:
                w = shapely.distance(parts[i], parts[k])
                least = min(least, (w, "%s at %s" % (ref(parts[i]), where(shapely.shortest_line(parts[i], parts[k])))))
                if w < WEB - 0.002:
                    narrow[ref(parts[i])].append(w)
        a, b = j.trees[l].query(parts, predicate="dwithin", distance=0.2)
        for i, k in zip(a, b):
            if bares[i] and j.group(l, k) not in bares[i]:
                c = shapely.distance(parts[i], j.tile[l][k])
                close = min(close, (c, "%s at %s" % (ref(parts[i]), where(shapely.shortest_line(parts[i], j.tile[l][k])))))
                if c < BARE - 0.002:
                    out.append("%.3f mm from an opening of %s to another net's copper at %s on %s" % (c, ref(parts[i]), where(shapely.shortest_line(parts[i], j.tile[l][k])), l))
    out = ["%s: %d webs of mask between two nets are narrower than %.2f mm, the least %.3f" % (r, len(w), WEB, min(w)) for r, w in sorted(narrow.items())] + out
    return out, n, least, close


def paste(d, want, placed, hand):
    out, n = [], 0
    by_hand = {l: Near([t.shape for t in d[l] if t.pad and t.pad[0] in hand]) for l in ("F_Cu", "B_Cu")}
    done = {}
    for l, p in (("F_Cu", "F_Paste"), ("B_Cu", "B_Paste")):
        flat = [t for t in d[l] if t.pad and t.pad[1] is not None and t.kind == "flash"]
        lands = Near([t.shape.buffer(0.006) for t in flat])
        for t in d[p]:
            n += 1
            if by_hand[l].at(t.shape).area:
                out.append("%s: paste at %s on a land for the hand" % (p, where(t.shape)))
            off = t.shape.difference(lands.at(t.shape)).area / t.shape.area
            if off > PASTE_OVER.get(t.pad[0] if t.pad else "", 0.02):
                out.append("%s: paste of %s at %s lies %.0f %% beside its pad" % (p, t.pad[0] if t.pad else "?", where(t.shape), 100 * off))
        done[l] = Near([t.shape for t in d[p]])
    drilled = STRtree(d["PTH"])
    by = collections.defaultdict(list)
    for t in d["F_Cu"]:
        if t.pad and t.pad[1] is not None and t.kind == "flash":
            by[t.pad].append(t.shape)
    for pad, shapes in sorted(by.items()):
        s = shapely.union_all(shapes)
        wide = [k for k in drilled.query(s, predicate="intersects") if d["PTH"][k].area > math.pi * 0.151 ** 2]
        if pad[0] in placed and not wide and s.intersection(done["F_Cu"].at(s)).area < 0.25 * s.area:
            out.append("%s.%s: paste on %.0f %% of it" % (*pad, 100 * s.intersection(done["F_Cu"].at(s)).area / s.area))
    return out, n


def balance(d, outer):
    x0, y0, x1, y1 = outer.bounds
    xm, ym = (x0 + x1) / 2, (y0 + y1) / 2
    quarters = [box(x0, ym, xm, y1), box(xm, ym, x1, y1), box(x0, y0, xm, ym), box(xm, y0, x1, ym)]
    share, out = {}, []
    for l in LAYERS:
        g = shapely.union_all([t.shape for t in d[l]])
        share[l] = [100 * g.intersection(q).area / q.area for q in quarters]
        if max(share[l]) - min(share[l]) > 40:
            out.append("%s: its quarters have %s %%" % (l, " ".join("%.0f" % s for s in share[l])))
    for a, b in zip(LAYERS[:3], LAYERS[::-1]):
        if abs(np.mean(share[a]) - np.mean(share[b])) > 25:
            out.append("%s has %.0f %%, %s %.0f %%" % (a, np.mean(share[a]), b, np.mean(share[b])))
    return out, share


def classes(names, pats=None):
    pats = pats if pats is not None else [p["pattern"] for p in json.load(open(os.path.join(ROOT, "hardware", "BenchRF.kicad_pro")))["net_settings"]["netclass_patterns"]]
    return ["%s binds no net" % p for p in pats if not any(fnmatch.fnmatchcase(n, p) for n in names)], len(pats)


def marks(d, outer):
    sys.path.insert(0, os.path.join(ROOT, "gen"))
    import place
    at = [(x + place.W / 2, place.H - y) for x, y in place.FIDUCIALS]
    out, copper, opened = [], Near([t.shape for t in d["F_Cu"]]), Near([t.shape for t in d["F_Mask"]])
    for x, y in at:
        dot, ring = Point(x, y).buffer(0.5, Q), Point(x, y).buffer(1.0, Q)
        cu, op = copper.at(ring).intersection(ring), opened.at(ring)
        if not cu.symmetric_difference(dot).area < 0.03:
            out.append("(%.2f, %.2f): in the opening lies %.2f mm2 of copper that is not the dot, or the dot lacks some" % (x, y, cu.symmetric_difference(dot).area))
        if not op.symmetric_difference(ring).area < 0.06:
            out.append("(%.2f, %.2f): the mask's opening is not a round one of 2 mm" % (x, y))
        if shapely.distance(outer.boundary, Point(x, y)) < 5 - 1e-6:
            out.append("(%.2f, %.2f): nearer than 5 mm to the edge" % (x, y))
    if len(at) < 3 or Polygon(at[:3]).area < 500:
        out.append("%d marks, or three in a line" % len(at))
    return out, "%d: %s" % (len(at), " ".join("(%g, %g)" % q for q in at))


def shell(d, j, named):
    """J51's shell, by HRO's drawing 8.94 mm wide, from its pads' openings to the board's edge and past it."""
    pads = [t.shape for t in d["F_Cu"] if t.pad and t.pad[0] == "J51"]
    signal = shapely.union_all([t.shape for t in d["F_Cu"] if t.pad and t.pad[0] == "J51" and t.pad[1] not in (None, "SH")]).bounds
    y = (signal[1] + signal[3]) / 2
    under = box(-1.0, y - 4.47, signal[0], y + 4.47).difference(shapely.union_all(pads).buffer(0.16, Q))
    ink = shapely.union_all([t.shape for t in d["F_Silkscreen"] if t.shape.intersects(under)])
    bare = [(named.get(j.group("F_Cu", k)), j.tile["F_Cu"][k].intersection(under).difference(ink)) for k in j.trees["F_Cu"].query(under, predicate="intersects")]
    out = ["%s runs bare under the shell at %s, %.2f mm2" % (n, where(g), g.area) for n, g in bare if n != "GND" and g.area > 0.02]
    return out, "%.1f mm2 of other nets' copper under it, all under ink" % sum(j.tile["F_Cu"][k].intersection(under).area for k in j.trees["F_Cu"].query(under, predicate="intersects")
                                                                              if named.get(j.group("F_Cu", k)) != "GND")


def held_down(d, j, named, step=0.4):
    x, y = np.meshgrid(np.arange(step / 2, 200, step), np.arange(step / 2, 74, step))
    pts = shapely.points(x.ravel(), y.ravel())
    held = STRtree([h.centroid for i, h in enumerate(d["PTH"]) if named.get(j.find(j.at + i)) == "GND"])
    rf = {p["pattern"] for p in json.load(open(os.path.join(ROOT, "hardware", "BenchRF.kicad_pro")))["net_settings"]["netclass_patterns"] if p["netclass"] == "RF50"}
    out, say = [], []
    for l in ("F_Cu", "B_Cu"):
        on = np.unique(STRtree([t for k, t in enumerate(j.tile[l]) if named.get(j.group(l, k)) == "GND"]).query(pts, predicate="within")[0])
        p = pts[on]
        _, far = held.query_nearest(p, return_distance=True, all_matches=False)
        _, line = STRtree([t.shape for t in d[l] if t.net in rf]).query_nearest(p, return_distance=True, all_matches=False)
        for what, m, limit in (("anywhere", far > 0, 4.6), ("by a line", line < 2, 3.0)):
            k = int(np.argmax(np.where(m, far, 0)))
            say.append("%s %s %.1f mm at %s" % (l, what, far[k], where(p[k])))
            if far[k] > limit:
                out.append("%s, %s: %.1f mm from the nearest ground hole at %s" % (l, what, far[k], where(p[k])))
    return out, "; ".join(say)


def check(d, want, names, cpl, hand, pats=None):
    """{check: ([faults], what was looked at)}"""
    r = {}
    bad, named, j = nets(d, want)
    pads = {t.pad for l in LAYERS for t in d[l] if t.pad and t.pad[1] is not None}
    r["nets"] = bad, "%d pads of %d parts, %d nets, %d plated holes; %d pieces of copper" % (len(pads), len({p[0] for p in pads}), len(names), len(d["PTH"]), sum(map(len, j.pieces.values())))
    loose = [(l, k) for l in LAYERS for k in range(len(j.pieces[l])) if j.find(j.first[l] + k) not in named]
    big = [(l, j.pieces[l][k]) for l, k in loose if j.pieces[l][k].area > 1.0]
    r["nets"] = bad, r["nets"][1] + "; %d pieces belong to no pad of the circuit%s" % (len(loose), ", over 1 mm2: " + ", ".join("%s %s %.1f" % (l, where(p), p.area) for l, p in big[:6]) if big else "")
    bad2 = [b for b in nets(d, want, NECK / 2)[0] if b not in bad]
    r["necks"] = bad2, "every layer %.2f mm smaller all round" % (NECK / 2)
    bad, least = gaps(j, GAP)
    r["gaps"] = bad, "the least %.3f mm, %s" % least
    bad, least = holes(d, j, named)
    r["holes"] = bad, "; ".join("%s: least %.3f mm, %s" % (k, *v) for k, v in sorted(least.items()))
    bad, least = rings(d)
    r["rings"] = bad, "the least %.3f mm, %s" % least
    bad, s, outer = edge(d, j)
    r["edge"] = bad, "the least %.3f mm" % s
    bad, n, least, close = mask(d, j, want)
    r["mask"] = bad, "%d pads; the narrowest web between two nets %.3f mm, %s; the nearest other copper to an opening %.3f mm, %s" % (n, *least, *close)
    placed = {row["Designator"] for row in cpl}
    bad, n = paste(d, want, placed, hand)
    r["paste"] = bad, "%d openings" % n
    have = {p[0] for p in pads}
    r["parts"] = ["%s is placed and has no pad" % x for x in sorted(placed - have)] + ["%s has pads and is not placed" % x for x in sorted(have - placed - hand) if any(p[0] == x for p in want) and not BARE_PADS.match(x)]
    r["parts"] = r["parts"] + ["%s is for the hand and is placed" % x for x in sorted(hand & placed)] + ["%s is for the hand and has no pad" % x for x in sorted(hand - have)], \
        "%d placed, %d for the hand, %d test pads" % (len(placed), len(hand), sum(1 for x in have if x.startswith("TP")))
    bad, share = balance(d, outer)
    r["balance"] = bad, "; ".join("%s %.0f %% (%s)" % (l, np.mean(share[l]), " ".join("%.0f" % x for x in share[l])) for l in LAYERS)
    bad, n = classes(names, pats)
    r["classes"] = bad, "%d patterns" % n
    r["marks"] = marks(d, outer)
    r["shell"] = shell(d, j, named)
    r["loose"] = held_down(d, j, named)
    return r


def plant(d, want, cpl):
    """Faults put into the plotted data, all at once: (data, placements, patterns, [(check, what its report must say)])."""
    d = {k: list(v) for k, v in d.items()}
    pad = lambda r, n, l="F_Cu": next(t for t in d[l] if t.pad == (r, n) and t.kind == "flash")      # noqa: E731
    dot = lambda x, y, w: Thing(Point(x, y).buffer(w / 2, Q), "", None, "flash")                      # noqa: E731
    out = []
    d["F_Cu"] = [t for t in d["F_Cu"] if not (t.net == "SYN_LE" and t.kind == "stroke")]
    out.append(("nets", "SYN_LE is in"))                                                             # a net's tracks forgotten
    twos = [r for r in sorted({x[0] for x in want}) if re.match(r"R\d+$", r) and want.get((r, "1")) and want.get((r, "2")) and "GND" not in (want[r, "1"], want[r, "2"]) and want[r, "1"] != want[r, "2"]
            and not {want[r, "1"], want[r, "2"]} & {"SYN_LE", "SYN_CE"}]            # resistors between two signals, to be bridged and bared
    a, b = pad(twos[0], "1"), pad(twos[0], "2")
    d["F_Cu"].append(Thing(LineString([a.shape.centroid, b.shape.centroid]).buffer(0.05), "", None, "stroke"))
    out.append(("nets", "%s and %s are joined" % tuple(sorted((want[a.pad], want[b.pad])))))         # a whisker of copper under a resistor
    gone = pad("C13", "1"); d["F_Cu"].remove(gone)
    out.append(("nets", "C13.1, on"))                                                                # a pad forgotten
    d["F_Cu"] = [t if not (t.net == "SYN_CE" and t.kind == "stroke") else t._replace(shape=t.shape.buffer(-0.04)) for t in d["F_Cu"]]
    out.append(("necks", "SYN_CE is in"))                                                            # tracks 0.07 mm wide
    a, b = pad("C14", "1").shape, pad("C14", "2").shape
    ax, ay, bx, by = a.centroid.x, a.centroid.y, b.centroid.x, b.centroid.y
    u = ((bx - ax) / math.hypot(bx - ax, by - ay), (by - ay) / math.hypot(bx - ax, by - ay))
    far = max((x - ax) * u[0] + (y - ay) * u[1] for x, y in a.exterior.coords) + 0.05 + 0.05
    d["F_Cu"].append(dot(ax + u[0] * far, ay + u[1] * far, 0.1)); out.append(("gaps", "0.050 mm on F_Cu"))      # a spatter of copper
    d["NPTH"].append(Point(100.0, 37.0).buffer(0.5, Q)); out.append(("holes", "NPTH hole (100.0"))   # a hole through the planes
    k = next(i for i, h in enumerate(d["PTH"]) if h.area < 0.05)
    c = d["PTH"][k].centroid
    d["PTH"][k] = translate(d["PTH"][k], 0.05, 0); out.append(("rings", "hole (%.2f, %.2f)" % (c.x + 0.05, c.y)))      # a hole drilled 0.05 mm beside its pad
    d["B_Cu"].append(dot(0.2, 37.0, 0.2)); out.append(("edge", "from the edge"))
    m = pad("J3", "2", "B_Cu").shape
    d["B_Mask"] = [t for t in d["B_Mask"] if not t.shape.contains(m.centroid)]; out.append(("mask", "J3.2 on B_Cu is open over only"))      # a jack's leg covered below
    m = pad("C12", "1").shape
    d["F_Mask"] = [t for t in d["F_Mask"] if not t.shape.contains(m.centroid)]; out.append(("mask", "C12.1 on F_Cu is open over only"))
    d["F_Mask"] = [t if not (t.pad and t.pad[0] == "U11") else t._replace(shape=t.shape.buffer(0.04)) for t in d["F_Mask"]]
    out += [("mask", "U11: "), ("mask", "0.050 mm from an opening of C14")]                          # openings 0.04 mm wider; the spatter above lies too near one
    r2 = twos[-1]; m = pad(r2, "1").shape
    d["F_Mask"].append(Thing(m.union(pad(r2, "2").shape).convex_hull, "", (r2, None), "flash")); out.append(("mask", "one opening bares 2 nets"))
    k = next(i for i, t in enumerate(d["F_Paste"]) if t.pad and t.pad[0] == "C11")
    d["F_Paste"][k] = d["F_Paste"][k]._replace(shape=translate(d["F_Paste"][k].shape, 0.3, 0.3)); out += [("paste", "F_Paste: paste of C11"), ("paste", "C11.")]
    d["B_Paste"].append(Thing(pad("J5", "2", "B_Cu").shape, "", None, "flash")); out.append(("paste", "on a land for the hand"))
    out.append(("parts", "%s has pads and is not placed" % cpl[7]["Designator"]))
    import place
    fx, fy = place.FIDUCIALS[1][0] + place.W / 2, place.H - place.FIDUCIALS[1][1]
    d["F_Cu"].append(Thing(Point(place.FIDUCIALS[0][0] + place.W / 2, place.H - place.FIDUCIALS[0][1]).buffer(0.3), "XJ4B", None, "stroke"))
    out.append(("nets", "is called XJ4B in the file and hangs on no pad of it"))                    # as the first marks were
    d["F_Cu"].append(dot(fx + 0.8, fy, 0.2)); out.append(("marks", "(%.2f, %.2f): in the opening" % (fx, fy)))        # a bright spot beside a mark
    d["PTH"] = [h for h in d["PTH"] if not (h.area < 0.08 and math.hypot(h.centroid.x - 178.5, h.centroid.y - 60) < 9)]
    d["F_Silkscreen"] = [t for t in d["F_Silkscreen"] if not (t.shape.bounds[0] < 6 and 27 < t.shape.centroid.y < 33)]
    out.append(("shell", "USB_5V runs bare under the shell"))                                        # the socket's ink forgotten
    out.append(("loose", "from the nearest ground hole at (1"))                                      # the title block without its vias, as it was until 2026-12-26
    d["In4_Cu"] = [t for t in d["In4_Cu"] if t.kind != "region"]; out.append(("balance", "In1_Cu has"))
    return d, cpl[:7] + cpl[8:], ["DC_*", "NOBODY_*"], out + [("classes", "NOBODY_*")]


def main():
    a = [x for x in sys.argv[1:] if not x.startswith("-")]
    path = a[0] if a else os.path.join(RELEASE, "BenchRF_gerbers.zip")
    beside = os.path.dirname(os.path.abspath(path))
    d = read(path)
    want, names = circuit()
    rows = lambda n: list(csv.DictReader(io.StringIO(open(os.path.join(beside, n), encoding="utf-8-sig").read())))      # noqa: E731
    cpl, hand = rows("BenchRF_cpl_jlcpcb_upload.csv"), {r["Designator"] for r in rows("hand_solder.csv")}
    if "--planted" in sys.argv:
        d, cpl, pats, expect = plant(d, want, cpl)
        r = check(d, want, names, cpl, hand, pats)
        lost = [(k, text) for k, text in expect if not any(text in b for b in r[k][0])]
        print("%d faults planted, %d found" % (len(expect), len(expect) - len(lost)))
        for k, text in lost:
            print("NOT FOUND by %s: %s; it said %s" % (k, text, r[k][0][:6]))
        return 1 if lost else 0
    r = check(d, want, names, cpl, hand)
    for k, (bad, n) in r.items():
        print("%-8s %s  [%s]" % (k, "ok" if not bad else "%d FAULTS" % len(bad), n))
        for b in bad[:12] + (["... and %d more" % (len(bad) - 12)] if len(bad) > 12 else []):
            print("         " + b)
    return 1 if any(b for b, _ in r.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
