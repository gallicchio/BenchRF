#!/usr/bin/env python3
"""JLCPCB's "Confirm Production file" against what was uploaded, before anybody confirms it.

    python3 tools/production_file.py mfg/production_2027-01-01/BenchRF_gerbers_Y34.zip [--draw DIR]      numpy and shapely; about a minute

The zip holds ok/ (their artwork, one file a layer, RS-274X in inches: tl l2 l3 l4 l5 bl copper, ts bs mask, to bo ink, drl holes, sk the holes to be
filled, ko the outline and the rails, vcut, qrt qrb the places of QR codes) and YG/ (the upload, echoed, and 4te.json, the order's record in GBK).

    echo        every file of the echoed upload is ours, byte for byte
    record      layers, thickness, copper, finish, colour, fill, impedance, the stack-up's sum; their remarks are printed to be read
    rails       where the panel is larger than the board, which edges are V-cut, and which pads and sockets lie there
    copper      each layer: what of ours is missing and what is new, past the allowance for etching; the allowance itself
    lines       the 0.32 mm lines and the gap beside them, measured across at many places
    tester      their copper, joined by their holes, against the circuit: no net open, no two joined; the least gap
    holes       every hole of ours is there, at its place and size, and no other; every one of 0.20 and 0.25 mm is among the filled
    mask, ink   as the copper
    pads        every pad, ring and mask opening by its own size: which grew or shrank otherwise than its layer. The layers' comparison above opens what it finds by
                0.02 mm and looks past 0.03, so a ring of 0.05 mm of new copper went unseen there (the raconAntenna session's find, 2027-01-01)
    close       the same comparison without opening, 0.005 mm past the usual growth: whatever no pad, ring or 0.32 mm line explains
    least       the least gap between two nets on each layer, and from a mask opening to another net's copper, as it will be when etching has taken the allowance

Exit 1 if anything is to be asked. The artwork is larger than the finished copper on purpose: etching takes it back.
"""
import collections, io, json, math, multiprocessing, os, re, sys, zipfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import plotted                                                               # finds a python with numpy and shapely by itself
from plotted import LAYERS, Joined, Near, Q, ROOT, Thing, where
import numpy as np, shapely
from shapely.affinity import translate
from shapely.geometry import LineString, Point, Polygon, box
UPLOAD = os.path.join(ROOT, "mfg", "as_uploaded_2026-12-28", "BenchRF_gerbers.zip")
THEIRS = dict(zip(LAYERS, ["tl", "l2", "l3", "l4", "l5", "bl"]), F_Mask="ts", B_Mask="bs", F_Silkscreen="to", B_Silkscreen="bo")
W, H, LINE, GAP = 200.0, 74.0, 0.32, 0.25
IN = 25.4
USUAL = lambda n: 0.001 if "Silk" in n else 0.013 if "Mask" in n else 0.0125 if n in ("F_Cu", "B_Cu") else 0.010      # noqa: E731   their growth a side, read off the first file
LEAST = 0.02                                                                 # a difference is opened by this radius: slivers of other chords go
SAME = {"F_Cu": 0.024, "B_Cu": 0.024, "F_Mask": 0.03, "B_Mask": 0.03, "F_Silkscreen": 0.03, "B_Silkscreen": 0.03}      # the allowance looked past, a side; else 0.03


def artwork(text):
    """[(dark, shape, kind, width)] of one file of ok/, mm, in the panel's frame."""
    macros, tools, out = {}, {}, []
    assert "%FSLAX26Y26*%" in text and "%MOIN*%" in text, "another number format"
    text = re.sub(r"%AM([^*]+)\*(.*?)%", lambda m: macros.__setitem__(m[1], [p.strip() for p in m[2].replace("\n", "").split("*") if p.strip()]) or "", text, flags=re.S)
    x = y = 0.0
    tool, dark, mode, region, ring, last = None, True, 1, None, [], 1
    for m in re.finditer(r"%([^%]*)%|([^*%\n]+)\*", text):
        c = (m[1] if m[1] is not None else m[2]).strip()
        if m[1] is not None:
            for c in [c for c in c.replace("\n", "").split("*") if c]:
                k = re.fullmatch(r"ADD(\d+)([A-Za-z_]\w*),?(.*)", c)
                if k:
                    a = [float(v) * IN for v in k[3].split("X") if v]
                    if k[2] == "C":
                        assert len(a) == 1; s = Point(0, 0).buffer(a[0] / 2, Q)
                    elif k[2] == "R":
                        s = box(-a[0] / 2, -a[1] / 2, a[0] / 2, a[1] / 2)
                    elif k[2] == "O":
                        w, h = a; r = min(a) / 2
                        s = (LineString([(-(w / 2 - r), -(h / 2 - r)), (w / 2 - r, h / 2 - r)]) if w != h else Point(0, 0)).buffer(r, Q)
                    else:
                        s = shapely.affinity.scale(plotted.macro(macros[k[2]], []), IN, IN, origin=(0, 0))
                    tools[int(k[1])] = (k[2], a[0] if a else 0, s)
                elif c in ("LPD", "LPC"):
                    dark = c == "LPD"
                elif not c.startswith(("FS", "MO")):
                    raise ValueError(c)
            continue
        if c.startswith("G04") or c in ("G75", "G90", "M02"):
            continue
        if c == "G36":
            region, ring = [], []; continue
        if c == "G37":
            for r in region + [ring]:
                if len(r) > 2:
                    p = Polygon(r); out.append((dark, p if p.is_valid else p.buffer(0), "region", 0))
            region, ring = None, []; continue
        k = re.fullmatch(r"(?:G54)?D(\d+)", c)
        if k and int(k[1]) >= 10:
            tool = tools[int(k[1])]; continue
        g = re.fullmatch(r"(?:G0?([123]))?(?:X(-?\d+))?(?:Y(-?\d+))?(?:I(-?\d+))?(?:J(-?\d+))?(?:D0?([123]))?", c)
        assert g, c
        mode = int(g[1]) if g[1] else mode
        if not any(g.groups()[1:]):
            continue
        nx, ny = float(g[2]) * IN / 1e6 if g[2] else x, float(g[3]) * IN / 1e6 if g[3] else y
        d = last = int(g[6]) if g[6] else last
        if d == 1:
            pts = [(nx, ny)]
            if mode in (2, 3):
                cx, cy = x + float(g[4] or 0) * IN / 1e6, y + float(g[5] or 0) * IN / 1e6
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
                out.append((dark, LineString([(x, y)] + pts).buffer(tool[1] / 2, Q) if (nx, ny) != (x, y) or len(pts) > 1 else Point(x, y).buffer(tool[1] / 2, Q), "stroke", tool[1]))
        elif d == 2:
            if region is not None:
                region.append(ring); ring = [(nx, ny)]
        else:
            out.append((dark, translate(tool[2], nx, ny), "flash", tool[1] if tool[0] == "C" else 0))
        x, y = nx, ny
    return out


def put_together(things):
    """The picture that dark and clear shapes leave, in their order."""
    at, run, now = Polygon(), [], True
    for dark, s in things + [(None, None)]:
        if dark is not now and run:
            u = shapely.union_all(run)
            at, run = at.union(u) if now else at.difference(u), []
        now = dark
        if s is not None:
            run.append(s)
    return at


def widened(s, r):
    """A shape grown by r, in tiles: a pour of 300,000 corners in one piece takes minutes."""
    return shapely.union_all([t.buffer(r, 4) for t in plotted.tiles(s, 2000)])


def differ(a, b, past):
    """Pieces of a that lie farther than `past` outside b."""
    d = a.difference(widened(b, past))
    return [p for p in shapely.get_parts(d.buffer(-LEAST, 4).buffer(LEAST * 1.05, 4).intersection(d)) if p.area > 5e-4]


def layer(job):
    """(layer, ours, theirs inside the board, theirs outside it, missing, new, strokes by width, seconds)"""
    name, ours, theirs, shift = job
    art = artwork(theirs)
    mine = put_together([(k, t.shape) for k, t in plotted.gerber(ours)])
    full = translate(put_together([(k, s) for k, s, _, _ in art]), *shift)
    board = box(-0.1, -0.1, W + 0.1, H + 0.1)
    inside, outside = full.intersection(board), full.difference(board)
    past = SAME.get(name, 0.03)
    widths = collections.Counter()
    for dark, s, kind, w in art:
        if kind == "stroke" and dark and w > 0.1:
            widths[round(w, 4)] += max(0.0, (s.area - math.pi * w * w / 4) / w)
    return name, mine, inside, outside, differ(mine, inside, past), differ(inside, mine, past), widths


def sizes_of(job):
    """(layer, {(what, its size, growth a side x and y): [places]}, pieces that nothing explains, pieces that fell short)"""
    name, ours, theirs, shift, mine, inside = job
    u = USUAL(name)
    art = [(translate(s, *shift), w) for dark, s, k, w in artwork(theirs) if k == "flash" and dark]
    tree = shapely.STRtree([s.centroid for s, _ in art]); out = collections.defaultdict(list); known = []
    side = lambda s: (s.bounds[2] - s.bounds[0], s.bounds[3] - s.bounds[1])                                  # noqa: E731
    things = [t for dark, t in plotted.gerber(ours) if dark]
    for t in things:
        if t.kind == "flash":
            a, near = side(t.shape), tree.query(t.shape.centroid.buffer(0.03), predicate="intersects")
            what = re.sub(r"\d+$", "", t.pad[0]) + " pad" if t.pad and t.pad[0] else "ring"
            if not len(near):
                out[what, (round(a[0], 2), round(a[1], 2)), None].append(where(t.shape)); known.append(t.shape); continue
            b = min((side(art[int(k)][0]) for k in near), key=lambda b: abs(b[0] - a[0]) + abs(b[1] - a[1]))
            g = (b[0] - a[0]) / 2, (b[1] - a[1]) / 2
            if max(abs(g[0] - u), abs(g[1] - u)) > 0.004:
                out[what, (round(a[0], 2), round(a[1], 2)), (round(g[0], 3), round(g[1], 3))].append(where(t.shape)); known.append(t.shape.buffer(max(0.0, *g) + 0.01))
    if name in ("F_Cu", "B_Cu"):                                             # the controlled lines grow by 0.019 a side
        wide = lambda s: (s.length / 2 - math.sqrt(max(0.0, s.length ** 2 / 4 - math.pi * s.area))) / (math.pi / 2)      # noqa: E731   a stroke's width, from its outline
        known += [t.shape.buffer(0.03) for t in things if t.kind == "stroke" and abs(wide(t.shape) - LINE) < 0.004]
    tree = shapely.STRtree(known) if known else None
    board = box(0.45, 0.45, W - 0.45, H - 0.45)
    alone = lambda d: [p for p in shapely.get_parts(d.intersection(board)) if p.area > 2e-4 and not (tree and shapely.union_all([known[int(k)].buffer(0.02) for k in tree.query(p, predicate="intersects")]).covers(p))]      # noqa: E731
    return name, dict(out), alone(inside.difference(widened(mine, u + 0.005))), alone(mine.difference(widened(inside, 0.004)))


def least_gaps(j):
    """{layer: (least gap between two nets' copper, where)}"""
    out = {}
    for l in LAYERS:
        P = j.tile[l]; a, b = j.trees[l].query(P, predicate="dwithin", distance=0.2); out[l] = (9.0, "")
        for i, k in zip(a, b):
            if i < k and j.group(l, i) != j.group(l, k):
                s = shapely.distance(P[i], P[k])
                if s < out[l][0]:
                    out[l] = (s, where(shapely.shortest_line(P[i], P[k])))
    return out


def openings(j, mask, l):
    """(least distance from an opening to copper that hangs on none of the nets it bares, where)"""
    out = (9.0, "")
    for m in shapely.get_parts(mask):
        if m.area > 100:
            continue                                                         # their line along the outline
        own = {j.group(l, k) for k in j.trees[l].query(m, predicate="intersects") if j.tile[l][k].intersection(m).area > 2e-3}
        for k in j.trees[l].query(m, predicate="dwithin", distance=0.2):
            if own and j.group(l, k) not in own:
                out = min(out, (shapely.distance(m, j.tile[l][k]), where(m)))
    return out


def across(shape, x, y, ux, uy, far=0.9):
    """(half width, distance to the next copper) from a line's middle to one side."""
    cut = shape.at(LineString([(x, y), (x + ux * far, y + uy * far)]))
    seg = LineString([(x, y), (x + ux * far, y + uy * far)]).intersection(cut)
    parts = sorted((Point(x, y).distance(p), Point(x, y).hausdorff_distance(p)) for p in shapely.get_parts(seg) if p.length > 0)
    return (parts[0][1], parts[1][0] if len(parts) > 1 else None) if parts and parts[0][0] < 1e-6 else (None, None)


def lines(ours, mine, theirs):
    """{what: [values]} across the 0.32 mm lines of one outer layer."""
    a, b, out = Near(plotted.tiles(mine)), Near(plotted.tiles(theirs)), collections.defaultdict(list)
    for m in re.finditer(r"%ADD(\d+)C,0\.320000\*%", ours):
        tool, now, at = m[1], None, None
        for c in re.finditer(r"^(?:D(\d+)|(G0[123])|X(-?\d+)Y(-?\d+)(.*?)D0([123]))\*$", re.sub(r"^G36\*$.*?^G37\*$", "", ours, flags=re.S | re.M), re.M):
            if c[1]:
                now = c[1]
            elif c[3]:
                p = int(c[3]) / 1e6, int(c[4]) / 1e6
                if c[6] == "1" and now == tool and not c[5] and at and math.dist(p, at) > 0.8:
                    n = max(1, int(math.dist(p, at) // 2)); u = (p[0] - at[0]) / math.dist(p, at), (p[1] - at[1]) / math.dist(p, at)
                    for i in range(n):
                        f = (i + 0.5) / n; x, y = at[0] + f * (p[0] - at[0]), at[1] + f * (p[1] - at[1])
                        for s in (1, -1):
                            for who, shape in (("ours", a), ("theirs", b)):
                                half, gap = across(shape, x, y, -u[1] * s, u[0] * s)
                                if half:
                                    out[who + " width"].append(2 * half)
                                    if gap:
                                        out[who + " gap"].append(gap - half)
                at = p
    return out


def tell(name, bad, text):
    print("%-8s %s  [%s]" % (name, "ok" if not bad else "%d TO ASK" % len(bad), text))
    for b in bad[:14] + (["... and %d more" % (len(bad) - 14)] if len(bad) > 14 else []):
        print("         " + b)
    return bool(bad)


def main():
    path = sys.argv[1]
    z = zipfile.ZipFile(path); mine = zipfile.ZipFile(UPLOAD)
    ok = {n[3:]: z.read(n).decode("latin-1") for n in z.namelist() if re.fullmatch(r"ok/\w+", n)}
    asked = False

    # ---- the echo and the record
    bad, seen = [], 0
    for n in [n for n in z.namelist() if re.fullmatch(r"YG/.*\.zip", n)]:
        e = zipfile.ZipFile(io.BytesIO(z.read(n))); got = {i.split("/")[-1]: e.read(i) for i in e.namelist() if not i.endswith("/")}; seen += 1
        bad += ["%s differs or is missing in %s" % (k, n) for k in mine.namelist() if got.get(k) != mine.read(k)] + ["%s is not ours" % k for k in set(got) - set(mine.namelist())]
    asked |= tell("echo", bad or ([] if seen else ["no echo in the zip"]), "%d files, in %d copies" % (len(mine.namelist()), seen))
    r = json.loads(z.read("YG/4te.json").decode("gbk"))
    want = {"layers": 6, "thickness": 1.6, "cu_outer": 1.0, "cu_inner": 0.5, "finished": "沉金", "color_sm": "绿", "color_ss": "白色", "via": "过孔塞树脂", "board_type": "FR-4", "tgBoardLevel": "TG155"}
    bad = ["%s: %s, not %s" % (k, r.get(k), v) for k, v in want.items() if r.get(k) != v]
    stack = sum(s[k] for s in r["camLaminatedConstructionDetailsList"] for k in ("topConductorThick", "botConductorThick")) / 1
    glass = [s["dielectricThick"] for s in r["camLaminatedConstructionDetailsList"] if s["dielectricThick"]]
    cores = [s for s in r["camLaminatedConstructionDetailsList"] if s["materialType"] == 2]                # a core is listed once for each of its two sides
    total = stack - sum(s["botConductorThick"] for s in cores) + sum(glass) - sum(s["dielectricThick"] for s in cores) / 2
    bad += [] if abs(total - 1.5544) < 0.002 else ["the stack-up adds up to %.4f mm, not 1.5544" % total]
    for i in r["camImpedanceList"]:
        w, g = i["recommendLineWidth"] * 0.0254, i["recommendLineToCopperSpacing"] * 0.0254
        bad += [] if abs(w - LINE) < 0.002 and abs(g - GAP) < 0.003 and i["recommendFinishedImpedanceValue"] == 50 else ["%s: they want %.3f mm with a gap of %.3f" % (i["impedanceLayer"], w, g)]
    asked |= tell("record", bad, "stack-up %.4f mm; %s" % (total, "; ".join("%s: %.1f ohm at %.3f mm wide, gap %.3f" % (i["impedanceLayer"], i["impedanceCalcResult"], i["recommendLineWidth"] * 0.0254, i["recommendLineToCopperSpacing"] * 0.0254) for i in r["camImpedanceList"])))
    print("         their remark: " + r["orderRemark"])

    # ---- the panel
    lone = lambda t: [(s, k, w) for dark, s, k, w in artwork(t)]                                            # noqa: E731
    panel = shapely.union_all([s for s, k, w in lone(ok["ko"]) if k != "flash"]).bounds
    half = 0.15 / 2
    px0, py0, px1, py1 = panel[0] + half, panel[1] + half, panel[2] - half, panel[3] - half
    ours_d = [s for s in plotted.drill(mine.read("BenchRF-PTH.drl").decode())]
    their_d = [(s, w) for s, k, w in lone(ok["drl"])]
    # the board's place in the panel: the shift that lays our holes on theirs
    sample = {(round(s.centroid.x, 2), round(s.centroid.y, 2)) for s, _ in their_d}
    votes = collections.Counter()
    for h in ours_d[:40]:
        votes.update({(round(x - h.centroid.x, 1), round(y - h.centroid.y, 1)) for x, y in sample})
    (sx, sy), n = votes.most_common(1)[0]
    shift = (-sx, -sy)
    left, right, low, high = sx - px0, px1 - sx - W, sy - py0, py1 - sy - H
    rails = {"the left short edge": left, "the right short edge": right, "the bottom long edge": low, "the top long edge": high}
    d_ours = plotted.read(UPLOAD)
    bad = []
    at_edge = lambda e: sorted({t.pad[0] for l in ("F_Cu", "B_Cu") for t in d_ours[l] if t.pad and re.match(r"J\d+$", t.pad[0]) and ((t.shape.bounds[1] < 0.25) if "bottom" in e else (t.shape.bounds[3] > H - 0.25) if "top" in e else (t.shape.bounds[0] < 0.25) if "left" in e else (t.shape.bounds[2] > W - 0.25))}, key=lambda j: int(j[1:]))      # noqa: E731
    for e, wide in rails.items():
        if wide > 0.3 and "long" in e:
            js = at_edge(e)
            bad.append("a rail of %.2f mm on %s, which the order forbids: the lands of %d edge jacks run to it (%s)" % (wide, e, len(js), ", ".join(js)))
    if max(left, right) < 0.3:
        bad.append("no rail on either short edge, where the order wants both")
    cuts = [translate(s, *shift).bounds for s, k, w in lone(ok["vcut"]) if k == "stroke" and max(s.bounds[2] - s.bounds[0], s.bounds[3] - s.bounds[1]) > 50]
    inner = [translate(s, *shift).bounds for s, k, w in lone(ok["ko"]) if k == "stroke" and s.bounds[2] - s.bounds[0] > 150]
    asked |= tell("rails", bad, "panel %.2f x %.2f mm, the board at (%.2f, %.2f) in it; rails: %s; %d long lines in vcut, %d in ko along x at y = %s" % (
        px1 - px0, py1 - py0, sx - px0, sy - py0, ", ".join("%s %.2f" % (e[4:], v) for e, v in rails.items()), len(cuts), len(inner), " ".join("%.2f" % ((b[1] + b[3]) / 2) for b in inner)))

    # ---- layer against layer
    need, _ = plotted.circuit()
    names = list(THEIRS)
    jobs = [(n, mine.read("BenchRF-%s.gbr" % n).decode(), ok[THEIRS[n]], shift) for n in names]
    with multiprocessing.Pool(min(10, max(2, (os.cpu_count() or 4) - 4))) as pool:
        got = {r[0]: r[1:] for r in pool.map(layer, jobs, chunksize=1)}
        copper = {n: got[n][1] for n in LAYERS}
        across_ = {n: pool.apply_async(lines, (mine.read("BenchRF-%s.gbr" % n).decode(), got[n][0], got[n][1])) for n in ("F_Cu", "B_Cu")}
        fine = pool.map_async(sizes_of, [(*jb, got[jb[0]][0], got[jb[0]][1]) for jb in jobs], chunksize=1)
        across_ = {n: v.get() for n, v in across_.items()}
        fine = {r[0]: r[1:] for r in fine.get()}
    lands, cut = collections.defaultdict(list), collections.defaultdict(list)
    for n in ("F_Cu", "B_Cu"):
        for t in d_ours[n]:
            b = t.shape.bounds
            if t.pad and re.match(r"J\d+$", t.pad[0]) and t.kind == "flash":
                for e, at, reach, far in (("bottom long edge", b[1], lambda g: g.bounds[1], b[1]), ("top long edge", H - b[3], lambda g: H - g.bounds[3], H - b[3]),
                                          ("left short edge", b[0], lambda g: g.bounds[0], b[0]), ("right short edge", W - b[2], lambda g: W - g.bounds[2], W - b[2])):
                    if at < 0.05:
                        g = got[n][1].intersection(box(b[0] + 0.02 if "long" in e else -1, b[1] + 0.02 if "short" in e else -1, b[2] - 0.02 if "long" in e else W + 1, b[3] - 0.02 if "short" in e else H + 1).intersection(t.shape.buffer(0.02)))
                        cut[(n, e, round(reach(g) - far, 2) if not g.is_empty else 9.0)].append(t.pad[0])
    bad = ["the centre pads of %d jacks end %.2f mm short of the %s on %s, where 0.20 is allowed: %s" % (len(js), c, e, n, ", ".join(sorted(js, key=lambda x: int(x[1:])))) for (n, e, c), js in sorted(cut.items()) if c > 0.21]
    asked |= tell("lands", bad, "; ".join("%s, %s: %d lands that ran to it now end %.2f mm before it" % (n, e, len(js), c) for (n, e, c), js in sorted(cut.items())))
    for n in names:
        ours, inside, outside, missing, new, widths = got[n]
        strips = [p for p in missing if n in LAYERS and min(p.bounds[1], H - p.bounds[3], p.bounds[0], W - p.bounds[2]) < 0.32 and min(p.bounds[3], H - p.bounds[1], p.bounds[2], W - p.bounds[0]) < 0.45]
        missing = [p for p in missing if p not in strips]
        if n in LAYERS:                                                      # a lost ring round a hole that nothing on this layer hangs on: their usual step
            tree = shapely.STRtree(ours_d)
            lost = [p for p in missing if len(tree.query(p.convex_hull.buffer(0.01), predicate="intersects"))]
            pads = [p for p in missing if p not in lost]
            own = shapely.STRtree([t.shape for t in d_ours[n] if t.kind != "flash"])        # strokes and pours: what a ring could be joined to
            kept = [p for p in lost if len(own.query(p.convex_hull, predicate="intersects"))]
            free, lost = len(lost) - len(kept), kept
        else:
            lost, pads, free = [], missing, 0
        bad = ["missing: %.3f mm2 at %s, %.2f x %.2f mm" % (p.area, where(p), p.bounds[2] - p.bounds[0], p.bounds[3] - p.bounds[1]) for p in sorted(pads, key=lambda p: -p.area)]
        bad += ["a ring or more gone at the hole %s, %.3f mm2" % (where(p.convex_hull), p.area) for p in sorted(lost, key=lambda p: -p.area)]
        bad += ["new: %.3f mm2 at %s, %.2f x %.2f mm" % (p.area, where(p), p.bounds[2] - p.bounds[0], p.bounds[3] - p.bounds[1]) for p in sorted(new, key=lambda p: -p.area)]
        if n not in LAYERS:                                                  # ink is cut out of the mask's openings; an opening may be wider, if it bares nothing
            if "Mask" in n:
                side = "F_Cu" if n[0] == "F" else "B_Cu"
                bared = lambda p: copper[side].intersection(p).difference(ours.buffer(0.05)).area                        # noqa: E731
                wider = [p for p in new if bared(p) < 0.05]; new = [p for p in new if bared(p) >= 0.05]
                bad = bad[:len(pads)] + ["new opening bares %.3f mm2 of copper at %s" % (bared(p), where(p)) for p in new]
                both = [x for x in shapely.get_parts(inside) if len({need.get(t.pad) or t.pad for t in d_ours[side] if t.pad and t.pad[1] is not None and t.kind == "flash" and t.shape.intersects(x) and t.shape.intersection(x).area > 1e-3}) > 1 and x.area < 100]
                bad += ["one opening over pads of two nets at %s" % where(x) for x in both]
            else:
                side = got["F_Mask" if n[0] == "F" else "B_Mask"][1].buffer(0.12)
                bad = [b for b, p in zip(bad, sorted(pads, key=lambda p: -p.area)) if p.difference(side).area > 2e-2] + bad[len(pads):]
        tiny = [b for b in bad if b.startswith("new:") and float(b.split()[1]) < 0.06 and n in LAYERS]
        bad = [b for b in bad if b not in tiny]
        edge = ours.length
        text = "area %.1f mm2, ours %.1f: %.4f mm more on every side on average; %d shapes outside the board" % (inside.area, ours.area, (inside.area - ours.area) / edge if edge else 0, len(shapely.get_parts(outside)))
        if strips:
            text += "; drawn back from the edge, to %.2f mm: %.0f mm2" % (min(inside.bounds[1], H - inside.bounds[3]), sum(p.area for p in strips))
        if free:
            text += "; %d rings gone at holes that nothing on this layer hangs on" % free
        if tiny:
            text += "; %d spots under 0.06 mm2 more, wider rings among them" % len(tiny)
        if n in ("F_Cu", "B_Cu"):
            text += "; strokes " + ", ".join("%.3f mm: %.0f mm long" % (w, v) for w, v in sorted(widths.items()) if v > 20)
        asked |= tell(n[:8], bad, text)
    for n, v in across_.items():
        q = lambda k: "%.3f (%.3f to %.3f, %d places)" % (np.median(v[k]), np.percentile(v[k], 2), np.percentile(v[k], 98), len(v[k]))      # noqa: E731
        print("lines    %s: width, ours %s, theirs %s; gap beside it, ours %s, theirs %s" % (n, q("ours width"), q("theirs width"), q("ours gap"), q("theirs gap")))

    # ---- the holes
    nplated = plotted.drill(mine.read("BenchRF-NPTH.drl").decode())
    place = {}
    for s, w in their_d:
        s = translate(s, *shift); place.setdefault((round(s.centroid.x, 1), round(s.centroid.y, 1)), []).append((s, w))
    sizes, bad, used, plated = collections.Counter(), [], set(), []
    spots = [(translate(s, *shift), w) for s, w in their_d]
    tree = shapely.STRtree([s for s, _ in spots])
    for kind, hs in (("plated", ours_d), ("unplated", nplated)):
        for h in hs:
            b = h.bounds; size = min(b[2] - b[0], b[3] - b[1]); slot = abs((b[2] - b[0]) - (b[3] - b[1])) > 0.02
            near = [int(k) for k in tree.query(h, predicate="intersects")]
            if not near:
                bad.append("no hole at %s, %s, %.2f mm" % (where(h), kind, size)); continue
            used.update(near)
            u = shapely.union_all([spots[k][0] for k in near])
            if kind == "plated":
                plated.append(u)
            off = u.centroid.distance(h.centroid)
            sizes["%s %.2f%s as %s" % (kind, size, " slot" if slot else "", "/".join(sorted({"%.3f" % spots[k][1] for k in near})))] += 1
            if off > 0.02:
                bad.append("the hole %s stands %.3f mm beside its place" % (where(h), off))
            if not slot and size < 0.3 and (len(near) != 1 or abs(spots[near[0]][1] - size) > 0.01):
                bad.append("the hole %s of %.2f mm is drilled %s" % (where(h), size, [round(spots[k][1], 3) for k in near]))
    for k, (s, w) in enumerate(spots):
        if k not in used and box(0, 0, W, H).intersects(s):
            bad.append("a hole that is not ours: %s, %.3f mm" % (where(s), w))
    out = [(round(s.centroid.x, 2), round(s.centroid.y, 2), round(w, 2)) for k, (s, w) in enumerate(spots) if k not in used]
    fill = [translate(s, *shift) for s, k, w in lone(ok["sk"]) if k == "flash"]
    ft = shapely.STRtree(fill)
    small = [h for h in ours_d if h.area < math.pi * 0.14 ** 2]
    bare = [h for h in small if not any(fill[int(k)].centroid.distance(h.centroid) < 0.03 for k in ft.query(h, predicate="intersects"))]
    bad += ["not among the filled: %s" % where(h) for h in bare]
    asked |= tell("holes", bad, "; ".join("%s: %d" % kv for kv in sorted(sizes.items())) + "; outside the board or new: %s" % out + "; filled %d of %d" % (len(small) - len(bare), len(small)))

    # ---- what a tester would say of their copper
    d = {n: [Thing(p, "", None, "region") for p in shapely.get_parts(copper[n])] for n in LAYERS}
    d["PTH"] = plated
    j = Joined(d)
    at = collections.defaultdict(lambda: collections.defaultdict(list)); bad = []
    for l in LAYERS:
        for t in d_ours[l]:
            if t.pad and t.pad[1] is not None and need.get(t.pad) and l in ("F_Cu", "B_Cu"):
                groups = j.of(l, t.shape.buffer(-0.02))
                bad += [] if groups else ["%s.%s has no copper on %s" % (*t.pad, l)]
                for g in groups:
                    at[need[t.pad]][g].append("%s.%s" % t.pad)
    owner = {}
    for n, groups in sorted(at.items()):
        if len(groups) > 1:
            bad.append("%s is in %d pieces: %s" % (n, len(groups), "; ".join(",".join(sorted(set(p))[:3]) for p in groups.values())))
        for g in groups:
            if owner.setdefault(g, n) != n:
                bad.append("%s and %s are joined" % (owner[g], n))
    tight, least = plotted.gaps(j, 0.07)                                     # of the artwork: etching widens it again
    asked |= tell("tester", sorted(set(bad)) + tight, "%d nets by %d pads; the least gap in the artwork %.3f mm, %s" % (len(at), sum(len(p) for g in at.values() for p in g.values()), *least))

    # ---- the sizes of pads, rings and openings, and what is left of the gaps
    for n in names:
        grown, new, short = fine[n]
        u = USUAL(n); rows = collections.defaultdict(list)
        for (what, size, g), at_ in grown.items():
            if g is not None or n not in LAYERS or what == "ring":
                rows[g].append((len(at_), what, size, at_[0]))
        text = []
        for g, v in sorted(rows.items(), key=lambda kv: -sum(x[0] for x in kv[1])):
            v.sort(key=lambda x: -x[0])
            text.append("%d %s: %s" % (sum(x[0] for x in v), "gone" if g is None else "by %+.3f x %+.3f mm a side" % g, ", ".join("%d %s %.2f x %.2f at %s" % (c, w, *s, a) for c, w, s, a in v[:3]) + (" ..." if len(v) > 3 else "")))
        bad = []
        if "Mask" in n:                                                      # an opening smaller than its pad makes the pad mask-defined
            side = "F_Cu" if n[0] == "F" else "B_Cu"
            was, now = Near(plotted.tiles(got[n][0])), Near(plotted.tiles(widened(got[n][1], 0.001)))
            bare = lambda m, t: m.at(t.shape).intersection(t.shape).area / t.shape.area                       # noqa: E731
            hidden = collections.Counter(re.sub(r"\d+$", "", t.pad[0]) for t in d_ours[side] if t.kind == "flash" and t.pad and t.pad[1] is not None and bare(was, t) > 0.98 and bare(now, t) < 0.99)
            bad = ["%d pads of %s parts are partly covered by mask now" % (c, k) for k, c in hidden.items()]
        asked |= tell("pads" if n in LAYERS else "opening", bad, "%s, usual growth %.4f mm a side; otherwise: %s" % (n, u, "; ".join(text) or "none"))
        big = lambda v: ", ".join("%s %.4f mm2" % (where(p), p.area) for p in sorted(v, key=lambda p: -p.area)[:5])      # noqa: E731
        print("close    %s: %d pieces past the usual growth that nothing explains (%.3f mm2)%s; %d short of ours (%.3f mm2)%s" % (
            n, len(new), sum(p.area for p in new), ", largest " + big(new) if new else "", len(short), sum(p.area for p in short), ", largest " + big(short) if short else ""))
    mine_j = Joined(d_ours)
    a, b = least_gaps(mine_j), least_gaps(j)
    bad = ["%s: %.3f mm at %s" % (l, b[l][0] + 2 * USUAL(l), b[l][1]) for l in LAYERS if b[l][0] + 2 * USUAL(l) < 0.0895]
    text = "between nets, ours then theirs after etching: " + ", ".join("%s %.3f / %.3f at %s" % (l, a[l][0], b[l][0] + 2 * USUAL(l), b[l][1]) for l in LAYERS)
    for m, l in (("F_Mask", "F_Cu"), ("B_Mask", "B_Cu")):
        x, y = openings(mine_j, got[m][0], l), openings(j, got[m][1], l)
        text += "; %s opening to other copper %.3f / %.3f at %s" % (m, x[0], y[0] + USUAL(l), y[1])
        bad += ["%s: an opening %.3f mm from another net's copper at %s" % (m, y[0] + USUAL(l), y[1])] if y[0] + USUAL(l) < 0.05 else []
    asked |= tell("least", bad, text)

    if "--draw" in sys.argv:
        import pickle
        where_to = sys.argv[sys.argv.index("--draw") + 1]
        pickle.dump({"got": got, "shift": shift, "ok": {k: [(dk, translate(s, *shift), kd, w) for dk, s, kd, w in artwork(ok[k])] for k in ("ko", "vcut", "drl", "sk", "qrt", "qrb")}}, open(os.path.join(where_to, "production.pickle"), "wb"))
    return 1 if asked else 0


if __name__ == "__main__":
    sys.exit(main())
