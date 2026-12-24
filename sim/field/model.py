#!/usr/bin/env python3
"""One window of the board as laid, for openEMS: every copper shape, the RF parts as bodies, the end-launch jack, and ports where
the chips' pins are. windows.py says which windows there are, run.py solves them, chain.py joins the results.

What is finer here than in sim/aslaid (which borrows sim/em_lib/em3d.py):
  - a port at a chip's pin is a lumped 50 ohm from the pad's inner end to the paddle, 0.2 to 0.25 mm away, which is where the signal
    and its return enter the package. The paddle, its vias and the pins beside it are the board's own;
  - resistors are ceramic with a film on top and wrapped ends, capacitors a metal block in ceramic ends, the ESD diode its
    capacitance between its ends: a current has to climb onto the part and down again;
  - the jack is the maker's: coax, flange, legs top and bottom, the round pin on its pad, the board's real edge.

The dielectrics have no loss (6 GHz permittivity) and the copper is perfect: chain.py puts the loss of sim/lines on every
millimetre. The mask fills the gaps beside the copper; its 15 um on top are left out (NOTES.md has what that costs).
Coordinates are the board file's: mm, x right, y down. z up, in the model only.
"""
import hashlib
import json
import math
import os
import shutil
import sys
import time

import numpy as np
from shapely.geometry import LineString, Point, box
from shapely.ops import unary_union

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
for d in ("gen", "tools", "sim/em_lib"):
    sys.path.insert(0, os.path.join(ROOT, d))
import em3d                                                             # noqa: E402
import launch_geom as LG                                                # noqa: E402
import launch_sma as LS                                                 # noqa: E402

RAW = os.environ.get("FIELD_RAW") or os.path.join(ROOT, "build", "field", "raw")
UNIT, NPML = 1e-3, 8
ORDER = em3d.ORDER
ZF0, ZF1, ZB0, ZB1 = em3d.ZF0, em3d.ZF1, em3d.ZB0, em3d.ZB1
ER = em3d.ER
# bodies: length, width, height, wrapped end (mm). TNPW0402 / RT0402, an 0201 resistor, an 0402 MLCC, ESD103-B1-02EL in TSSLP-2 (0.62 x 0.32 x 0.31)
BODY = {"R": (1.0, 0.5, 0.35, 0.25), "r": (0.6, 0.3, 0.23, 0.12), "C": (1.0, 0.5, 0.50, 0.25), "D": (0.62, 0.32, 0.31, 0.20)}
ER_ALUMINA = 9.8
COAX_MM = 5.0
JACK_CODE = "3"                                                         # the same for what only the jacks' windows have
COAX = dict(d_i=1.27, d_o=4.10, er=2.05)                                # SMA, PTFE: 50 ohm
LEG_W, LEG_T, FLANGE_T = 0.81, 0.30, 0.6                                # sim/launch/endlaunch.py, from the maker's drawing
CODE = "3"                                                              # goes into every hash: raise it when the model changes


def zrange(l):
    return em3d.zrange(l)


def simple(g):
    """A shape as polygons without holes: each hole is cut open by a line through its middle."""
    out, todo = [], em3d.polys(g)
    while todo:
        q = todo.pop()
        if not q.interiors:
            out.append(q)
            continue
        c = q.interiors[0].centroid
        a, b, d, e = q.bounds
        wide = d - a > e - b
        halves = (box(a - 1, b - 1, c.x, e + 1), box(c.x, b - 1, d + 1, e + 1)) if wide else (box(a - 1, b - 1, d + 1, c.y), box(a - 1, c.y, d + 1, e + 1))
        for h in halves:
            todo += em3d.polys(q.intersection(h))
    return out


class Window:
    """rect: x0, y0, x1, y1 (mm). floor: "In2.Cu", a PEC floor there, or None, the whole stack with air below it.
    ports: {n: spec}; spec is ("pad", ref, num) | ("line", net, edge) | ("coax", ref, "B" or "S")."""

    def __init__(self, B, name, rect, ports, focus=None, floor="In2.Cu", res=(0.09, 0.15, 0.4), air=1.0, parts=None, skip=(), line_len=0.6,
                 lens=None, only=None, cut=()):
        self.B, self.name, self.rect, self.ports = B, name, tuple(rect), ports
        self.focus, self.floor, self.res, self.air = focus, floor, res, air
        self.values, self.skip, self.line_len, self.lens = parts or {}, set(skip), line_len, lens or {}      # lens: {(net, edge): mm from the edge to the port's plane}
        self.fat = 0.0                                                  # a trial: ground barrels as wide as this, on mesh lines at a jack
        self.more = ([], [])                                            # more mesh lines wanted, x and y
        self.er = {}                                                    # a trial: other dielectric constants, as {"prepreg": 4.4}
        self.only, self.cut = only, cut                                 # only: these nets and GND; cut: boxes with no copper of a signal
        self.W = B.window(*rect)
        self.pads = {}
        for p in self.W.pads:
            if p["num"]:
                k = (p["ref"], p["num"])
                if k not in self.pads or p["shape"].area > self.pads[k]["shape"].area:      # a paddle's paste pads have its number too
                    self.pads[k] = p
        self.layers = [l for l in ORDER if floor is None or ORDER.index(l) <= ORDER.index(floor)]
        self.jack = next((s for s in ports.values() if s[0] == "coax"), None)
        assert not (self.jack and floor), "a jack reaches below the board: no floor"
        self._ports()
        self._bodies()

    # ---- what is in it
    def _bodies(self):
        """The two-ended parts on the ports' nets, and those reached through them by less than 1 kohm (the matching pads)."""
        self.bodies, nets, r = [], {p["net"] for p in self.P.values()} - {"GND"}, box(*self.rect).buffer(-0.2)
        two = [(ref, kind, val, self.pads[(ref, "1")], self.pads[(ref, "2")]) for ref, (kind, val) in sorted(self.values.items())
               if ref not in self.skip and (ref, "1") in self.pads and (ref, "2") in self.pads]
        two = [t for t in two if r.contains(t[3]["shape"]) and r.contains(t[4]["shape"])]
        for _ in range(6):
            for ref, kind, val, a, b in two:
                if {a["net"], b["net"]} & nets and (kind == "C" or kind == "R" and val < 1e3):
                    nets |= {a["net"], b["net"]} - {"GND"}
        self.nets = nets
        for ref, kind, val, a, b in two:
            if {a["net"], b["net"]} & nets:
                self.bodies.append((ref, kind, val, a["xy"], b["xy"]))

    def _ports(self):
        self.P = {}
        for n, s in self.ports.items():
            if s[0] == "pad":
                p, ep = self.pads[(s[1], s[2])]["shape"].bounds, self._paddle(s[1])
                x, y = (p[0] + p[2]) / 2, (p[1] + p[3]) / 2
                if p[2] < ep[0] or p[0] > ep[2]:
                    a, d = (p[2], ep[0]) if p[2] < ep[0] else (p[0], ep[2]), "x"
                    start, stop = [a[0], p[1]], [a[1], p[3]]
                else:
                    a, d = (p[3], ep[1]) if p[3] < ep[1] else (p[1], ep[3]), "y"
                    start, stop = [p[0], a[0]], [p[2], a[1]]
                self.P[n] = dict(kind="pad", start=start, stop=stop, dir=d, xy=(x, y), net=self.pads[(s[1], s[2])]["net"])
            elif s[0] == "line":
                self.P[n] = self._line(n, s[1], s[2])
            else:
                self.P[n] = dict(kind="coax", x=self.pads[(s[1], "1")]["xy"][0], side=s[2], net=self.pads[(s[1], "1")]["net"])

    def _paddle(self, ref):
        g = max((p for (r, _), p in self.pads.items() if r == ref), key=lambda p: p["shape"].area)
        assert g["net"] == "GND", (ref, g["net"])
        return g["shape"].bounds

    def _line(self, n, net, edge):
        x0, y0, x1, y1 = self.rect
        e = {"x0": ((x0, y0), (x0, y1)), "x1": ((x1, y0), (x1, y1)), "y0": ((x0, y0), (x1, y0)), "y1": ((x0, y1), (x1, y1))}[edge]
        hit = []
        for (l, nn, xa, ya, xb, yb, w) in self.B.items["tracks"]:
            if nn == net and LineString([(xa, ya), (xb, yb)]).intersects(LineString(e)) and w > 0.25:
                hit.append((l, w, xa, ya, xb, yb))
        if len(hit) != 1:
            raise ValueError("%s: %d tracks of %s cross %s" % (self.name, len(hit), net, edge))
        l, w, xa, ya, xb, yb = hit[0]
        ax = edge[0]
        if abs((ya - yb) if ax == "x" else (xa - xb)) > 1e-3:
            raise ValueError("%s: %s does not cross %s at a right angle" % (self.name, net, edge))
        L = self.lens.get((net, edge), self.line_len)
        c = {"x0": (x0 + L, ya), "x1": (x1 - L, ya), "y0": (xa, y0 + L), "y1": (xa, y1 - L)}[edge]
        s = LineString([(xa, ya), (xb, yb)])
        far = [p["shape"].distance(Point(c)) for p in self.W.pads if p["net"] == net] + [
            math.dist(c, (v["x"], v["y"])) - v["size"] / 2 for v in self.W.vias if v["net"] == net]
        if s.distance(Point(c)) > 1e-3 or min(far + [9]) < 0.15:
            raise ValueError("%s: port %s's plane %s is not on a plain piece of %s" % (self.name, n, c, net))
        return dict(kind="line", net=net, edge=edge, layer=l, w=w, c=c, ref="In1.Cu" if l == "F.Cu" else "In4.Cu")

    def shapes(self):
        """[(layer, polygon without holes, net)], clipped to the window; what touches on one net is one shape."""
        r = box(*self.rect)
        cuts = unary_union([box(*q) for q in self.cut]) if self.cut else None
        got = {}

        def add(l, g, net, ext):
            if l not in self.layers or not g.intersects(r) or (l == self.floor) or (self.only and net != "GND" and net not in self.only):
                return
            g = g.intersection(r)
            if cuts is not None and net != "GND":
                g = g.difference(cuts)
            got.setdefault((l, net or "-"), []).append((g, ext))
        for (l, net, xa, ya, xb, yb, w) in self.B.items["tracks"]:
            add(l, LineString([(xa, ya), (xb, yb)]).buffer(w / 2, 8) if (xa, ya) != (xb, yb) else Point(xa, ya).buffer(w / 2, 8), net, True)
        for p in self.W.pads:
            for l in p["layers"]:
                add(l, p["shape"], p["net"], False)
        for (l, net, g) in self.B.items["fills"]:
            add(l, g, net, True)
        m = em3d.Model.__new__(em3d.Model)
        m.B = self.B
        for v in self.W.vias:
            for l in self.layers:
                if em3d.Model._via_pad(m, v, l):
                    add(l, Point(v["x"], v["y"]).buffer(v["size"] / 2, 16), v["net"], False)
        out, self.edge = [], {}                                         # edge: what runs on through the window's edge, by layer
        for (l, net), gs in sorted(got.items()):
            self.edge.setdefault(l, []).extend(g for g, ext in gs if ext)
            out += [(l, q, net) for q in simple(unary_union([g for g, _ in gs]).simplify(0.003)) if q.area > 1e-5]
        return out

    def barrels(self):
        x0, y0, x1, y1 = self.rect
        out = []
        for d in self.W.drills:
            if not d["plated"] or not (x0 < d["x"] < x1 and y0 < d["y"] < y1) or (self.floor and d["net"] != "GND"):
                continue                                                # over a floor only ground reaches it: the others stop above it
            out.append((round(d["x"], 4), round(d["y"], 4), d["d"] / 2))
        return sorted(set(out))

    def key(self):
        """A hash of all that is solved: a changed board solves again only the windows in which something changed."""
        x0, y0 = self.rect[:2]
        q = lambda v: round(v, 3)                                       # noqa: E731
        s = sorted((l, net == "GND", tuple((q(x - x0), q(y - y0)) for x, y in g.exterior.coords)) for l, g, net in self.shapes())
        rel = [(k, kd, v, q(a[0] - x0), q(a[1] - y0), q(b[0] - x0), q(b[1] - y0)) for k, (_, kd, v, a, b) in enumerate(self.bodies)]
        w = [("fat%g" % self.fat if self.fat else "") + ("er%s" % sorted(self.er.items()) if self.er else "") + CODE + ("j" + JACK_CODE if self.jack else ""), q(self.rect[2] - x0), q(self.rect[3] - y0), self.floor, self.res, self.air, self.focus and [[q(c) for c in f] for f in self.foci()],
             s, rel, [[q(v - o) for v in ls] for ls, o in zip(self.lines(), (x0, y0))], [(q(x - x0), q(y - y0), r) for x, y, r in self.barrels()], sorted((n, p["kind"]) for n, p in self.P.items())]
        return hashlib.sha1(json.dumps(w).encode()).hexdigest()[:10]

    # ---- the model
    def foci(self):
        f = [tuple(q) for q in (self.focus or [])]
        for p in self.P.values():
            if p["kind"] == "line":
                f.append((p["c"][0] - 0.45, p["c"][1] - 0.45, p["c"][0] + 0.45, p["c"][1] + 0.45))
            elif p["kind"] == "pad" and not self.focus:
                f.append((p["xy"][0] - 0.5, p["xy"][1] - 0.5, p["xy"][0] + 0.5, p["xy"][1] + 0.5))
        return f

    def lines(self):
        """The mesh lines wanted: the edges of what carries the signal. Ground vias need none at this step."""
        fx, fy = list(self.more[0]), list(self.more[1])
        nets = self.nets
        for (l, net, xa, ya, xb, yb, w) in self.B.items["tracks"]:
            if net in nets and l in self.layers and w > 0.25 and LineString([(xa, ya), (xb, yb)]).intersects(box(*self.rect)):
                # a copper edge a sixth of a step outside a mesh line acts as wide as it is drawn. On the line itself the board's line came
                # out at 47.1 ohm with this step and 48.4 with half of it, a third of a step outside at 52.7 and 51.3: both go to 49.9
                t, u = self.res[0] / 6, self.res[0] * 5 / 6
                e = [k * v for k in (-1, 1) for v in (w / 2 - t, w / 2 + u, w / 2 + LS_GAP - u, w / 2 + LS_GAP + t)]
                if abs(ya - yb) < 1e-6:
                    fy += [ya + v for v in e]
                if abs(xa - xb) < 1e-6:
                    fx += [xa + v for v in e]
        for v in self.W.vias:
            if v["net"] in nets:
                fx += [v["x"] - v["drill"] / 2, v["x"] + v["drill"] / 2]
                fy += [v["y"] - v["drill"] / 2, v["y"] + v["drill"] / 2]
        for p in self.P.values():
            if p["kind"] == "pad":
                fx += [p["start"][0], p["stop"][0]]
                fy += [p["start"][1], p["stop"][1]]
        for ref, kind, val, a, b in self.bodies:
            if not {self.pads[(ref, "1")]["net"], self.pads[(ref, "2")]["net"]} & nets:
                continue
            L, W, H, e = BODY[kind]
            cx, cy = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            along = [-L / 2, -L / 2 + e, L / 2 - e, L / 2]
            if abs(a[0] - b[0]) > abs(a[1] - b[1]):
                fx += [cx + v for v in along]
                fy += [cy - W / 2, cy + W / 2]
            else:
                fy += [cy + v for v in along]
                fx += [cx - W / 2, cx + W / 2]
        return fx, fy

    def build(self, CSX, FDTD, excite):
        rf, rm, rr = self.res
        x0, y0, x1, y1 = self.rect
        out = (NPML + 1) * rr + (rr - rf) / LS.GRADE_K + rr
        X0, X1, Y0, Y1 = x0 - out, x1 + out, y0 - out, y1 + out
        zb = em3d.ZPL[self.floor] if self.floor else ZB0 - self.air
        zt = ZF1 + self.air
        pec = CSX.AddMetal("PEC")
        edge_y = None
        bx0, by0, bx1, by1 = X0, Y0, X1, Y1                             # the laminate's extent: it ends at the board's edge at a jack
        if self.jack:
            j = next(p for p in self.P.values() if p["kind"] == "coax")
            s, edge_y = (1, 0.0) if j["side"] == "B" else (-1, BOARD_H)
            by0, by1 = (0.0, Y1) if s > 0 else (Y0, BOARD_H)
            if s > 0:                                                   # coax enough that the source's stray fields are gone at the port's plane
                Y0 -= COAX_MM
            else:
                Y1 += COAX_MM
            zt = max(zt, ZF1 + LG.PIN_D / 2 + LG.FLANGE / 2 + 0.6)
            if not self.floor:
                zb = min(zb, ZF1 + LG.PIN_D / 2 - LG.FLANGE / 2 - 0.6)
        for k, (za, zz, m) in enumerate(LS.SLABS):
            lo, hi = max(za, zb), min(zz, zt)
            if hi > lo:
                CSX.AddMaterial("d%d" % k, epsilon=self.er.get(m, ER[m])).AddBox([bx0, by0, lo], [bx1, by1, hi], priority=1)
        CSX.AddMaterial("maskF", epsilon=ER["mask"]).AddBox([bx0, by0, ZF0], [bx1, by1, ZF1], priority=2)
        if not self.floor:
            CSX.AddMaterial("maskB", epsilon=ER["mask"]).AddBox([bx0, by0, ZB0], [bx1, by1, ZB1], priority=2)
        for l, g, net in self.shapes():
            za, zz = zrange(l)
            pts = np.array(g.exterior.coords)[:-1].T
            pr = 12 if net != "GND" else 10
            if za == zz:
                pec.AddPolygon([list(pts[0]), list(pts[1])], norm_dir="z", elevation=za, priority=pr)
            else:
                pec.AddLinPoly([list(pts[0]), list(pts[1])], norm_dir="z", elevation=za, length=zz - za, priority=pr)
        for l, gs in self.edge.items():
            za, zz = zrange(l)
            for (a0, b0, a1, b1) in em3d._edge_extrusions(unary_union(gs), self.rect, (X0, Y0, X1, Y1), rf):
                if edge_y is not None and not (by0 - 1e-6 <= b0 and b1 <= by1 + 1e-6):
                    continue
                pec.AddBox([a0, b0, za], [a1, b1, zz], priority=10)
        for x, y, r in self.barrels():
            if self.fat and self.jack:
                pec.AddBox([x - self.fat / 2, y - self.fat / 2, max(zb, ZB0)], [x + self.fat / 2, y + self.fat / 2, ZF1], priority=40)
                continue
            pec.AddCylinder([x, y, max(zb, ZB0) if not self.floor else zb], [x, y, ZF1], radius=r, priority=40)
        zextra = self._parts(CSX, pec)
        if self.jack:
            zextra += self._jack(CSX, pec, j, s, edge_y)
        # ---- the mesh
        fx, fy = self.lines()
        if self.jack:
            jx, jy = self._jack_lines(j, s, edge_y)
            fx, fy = jx + fx, jy + fy                                   # the first of two that are close is kept
        foc = self.foci()

        def res_of(ax):
            lo_, hi_ = (x0, x1) if ax == "x" else (y0, y1)

            def f(v):
                if not lo_ <= v <= hi_:
                    return rr
                for a0, b0, a1, b1 in foc:
                    a, b = (a0, a1) if ax == "x" else (b0, b1)
                    if a - 0.15 <= v <= b + 0.15:
                        return rf
                return rm
            return f
        xs = LS.grade(self._keep(fx, x0, x1, rf) + [x0, x1, X0, X1], res_of("x"), merge=0.4)
        ys = LS.grade(self._keep(fy, y0, y1, rf) + [y0, y1, Y0, Y1], res_of("y"), merge=0.4)
        zs = [zb, zt, ZF0, ZF1] + [em3d.ZPL[l] for l in self.layers if l not in ("F.Cu", "B.Cu")] + ([] if self.floor else [ZB0, ZB1])

        def zres(z):
            base = 0.07 if (ZB0 - 0.35 if not self.floor else zb) <= z <= ZF1 + (LG.PIN_D + 0.1 if self.jack else 0.35) else 0.25
            return min([base] + [(b - a) / (4 if m == "prepreg" and b >= em3d.ZPL["In1.Cu"] + 0.05 else 3) for a, b, m in LS.SLABS if a - 1e-9 <= z <= b + 1e-9])
        for z in zextra:
            if zb < z < zt and min(abs(z - q) for q in zs) > 0.045:
                zs.append(z)
        zp = (NPML + 1) * 0.25 + (0.25 - 0.07) / LS.GRADE_K + 0.25
        zs = LS.grade(zs + [zt + zp] + ([] if self.floor else [zb - zp]), zres, merge=0.25)
        mesh = CSX.GetGrid()
        mesh.SetDeltaUnit(UNIT)
        for a, v in (("x", xs), ("y", ys), ("z", zs)):
            mesh.SetLines(a, v)
        # ---- the ports
        ports = {}
        for n, p in sorted(self.P.items()):
            ex = 1 if n == excite else 0
            if p["kind"] == "pad":
                ports[n] = FDTD.AddLumpedPort(n, 50.0, p["start"] + [ZF0], p["stop"] + [ZF1], p["dir"], excite=ex, priority=50)
            elif p["kind"] == "line":
                e, w = p["edge"], p["w"]
                a, b = zrange(p["layer"])
                zref = zrange(p["ref"])[0]
                zs0 = a if zref < a else b
                k = 0 if e[0] == "x" else 1
                far, near = {"x0": (X0, x0), "x1": (X1, x1), "y0": (Y0, y0), "y1": (Y1, y1)}[e]
                start, stop = [0, 0, zs0], [0, 0, zref]
                start[k], stop[k] = far, p["c"][k]
                start[1 - k], stop[1 - k] = p["c"][1 - k] - w / 2, p["c"][1 - k] + w / 2
                prt = FDTD.AddMSLPort(n, pec, start, stop, "xy"[k], "z", excite=ex, FeedShift=abs(far - near) + 0.15, MeasPlaneShift=abs(far - p["c"][k]), priority=50)
                for prop in prt.port_props:                             # the strip is thick: the current probes span it
                    if "_it" in prop.GetName():
                        for prim in prop.GetAllPrimitives():
                            u, v = list(prim.GetStart()), list(prim.GetStop())
                            u[2], v[2] = a, b
                            prim.SetStart(u)
                            prim.SetStop(v)
                ports[n] = prt
            else:
                zc = ZF1 + LG.PIN_D / 2
                far = Y0 if s > 0 else Y1
                ports[n] = FDTD.AddCoaxialPort(n, pec, None, [p["x"], far, zc], [p["x"], edge_y - s * FLANGE_T, zc], "y", COAX["d_i"] / 2, COAX["d_o"] / 2,
                                               COAX["d_o"] / 2 + 0.35, excite=ex, FeedShift=(NPML + 1) * rr, MeasPlaneShift=abs(far - edge_y) - FLANGE_T - 1.6, priority=40)
        info = dict(cells=len(xs) * len(ys) * len(zs), grid=[len(xs), len(ys), len(zs)], least=[round(float(min(np.diff(v))), 4) for v in (xs, ys, zs)],
                    ratio=[round(LS.grade_check(v)[0], 2) for v in (xs, ys, zs)], parts=[(b[0], b[1], b[2]) for b in self.bodies], rect=self.rect, floor=self.floor)
        return ports, info

    @staticmethod
    def _keep(v, lo, hi, rf):
        """Features inside the window, none closer than 0.55 of a fine cell to one that is kept."""
        out = []
        for a in v:
            if lo + 0.02 < a < hi - 0.02 and all(abs(a - b) > 0.55 * rf for b in out):
                out.append(a)
        return out

    def _parts(self, CSX, pec):
        z = []
        for k, (ref, kind, val, a, b) in enumerate(self.bodies):
            L, W, H, e = BODY[kind]
            cx, cy = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            ux = abs(a[0] - b[0]) > abs(a[1] - b[1])

            def bx(p, u0, u1, w, z0, z1, pr):
                q = ([cx + u0, cy - w / 2, z0], [cx + u1, cy + w / 2, z1]) if ux else ([cx - w / 2, cy + u0, z0], [cx + w / 2, cy + u1, z1])
                p.AddBox(q[0], q[1], priority=pr)
            z0 = ZF1
            for sgn in (-1, 1):
                u = sorted((sgn * L / 2, sgn * (L / 2 - e)))
                bx(pec, u[0], u[1], W, z0, z0 + H, 36)
            g = L / 2 - e
            if kind == "C" and val >= 1e-11:                            # its electrodes, a block 0.07 off the laminate's side: a short from 0.1 GHz up
                bx(pec, -g, g, W * 0.7, z0 + 0.07, z0 + H - 0.07, 35)
                z += [z0 + 0.07, z0 + H - 0.07, z0 + H]
            elif kind in "Rr":                                          # alumina, the film on its upper face
                bx(CSX.AddMaterial("al%d" % k, epsilon=ER_ALUMINA), -g, g, W, z0, z0 + H, 30)
                el = CSX.AddLumpedElement("R%d_%s" % (k, ref), ny=0 if ux else 1, caps=True, LEtype=0, R=float(val))
                bx(el, -g, g, W * 0.7, z0 + H - 0.05, z0 + H, 35)
                z += [z0 + H - 0.05, z0 + H]
            else:                                                       # the diode, or a capacitor small enough to matter
                el = CSX.AddLumpedElement("C%d_%s" % (k, ref), ny=0 if ux else 1, caps=True, LEtype=0, C=float(val))
                bx(el, -g, g, W * 0.7, z0 + 0.05, z0 + H - 0.05, 35)
                z += [z0 + 0.05, z0 + H - 0.05, z0 + H]
        return z

    def _jack(self, CSX, pec, j, s, e):
        x, zc = j["x"], ZF1 + LG.PIN_D / 2
        Y = lambda d: e + s * d                                         # noqa: E731
        ro, ri, fl = COAX["d_o"] / 2, COAX["d_i"] / 2, LG.FLANGE / 2
        lo = max(zc - fl, em3d.ZPL[self.floor]) if self.floor else zc - fl
        pec.AddBox([x - fl, Y(-FLANGE_T), lo], [x + fl, Y(0), zc + fl], priority=30)
        far = self.rect[1] - 20 if s > 0 else self.rect[3] + 20
        CSX.AddMaterial("PTFE", epsilon=COAX["er"]).AddCylinder([x, far, zc], [x, Y(0), zc], radius=ro, priority=35)
        for sx in (-1, 1):
            c = x + sx * LG.PITCH
            pec.AddBox([c - LEG_W / 2, Y(-FLANGE_T), ZF1], [c + LEG_W / 2, Y(LG.GPAD_X0 + LG.GPAD_LEN), ZF1 + LEG_T], priority=36)
            if not self.floor:
                pec.AddBox([c - LEG_W / 2, Y(-FLANGE_T), ZB0 - LEG_T], [c + LEG_W / 2, Y(LG.GPAD_X0 + LG.GPAD_LEN), ZB0], priority=36)
        pec.AddCylinder([x, Y(-FLANGE_T - 0.05), zc], [x, Y(0), zc], radius=ri, priority=57)
        pec.AddCylinder([x, Y(-0.05), zc], [x, Y(LG.PIN_LEN), zc], radius=LG.PIN_D / 2, priority=57)
        return [zc, zc + LG.PIN_D / 2, zc + ri, zc - ri, zc + ro, zc - ro, zc + fl, zc - fl, ZF1 + LEG_T, ZB0 - LEG_T]

    def _jack_lines(self, j, s, e):
        """As the lines' edges (lines()): copper ends a sixth of a step outside a mesh line."""
        x, d = j["x"], self.res[1]
        t, u = d / 6, d * 5 / 6
        g0 = LG.PAD_W / 2 + LG.GAP_PAD
        half = [LG.PAD_W / 2 - t, LG.PAD_W / 2 + u, g0 - u, g0 + t, LG.PITCH - LEG_W / 2 + t, LG.PITCH + LEG_W / 2 - t, LG.FLANGE / 2, COAX["d_i"] / 2, COAX["d_o"] / 2]
        fx = [x] + [x + k * v for v in half for k in (-1, 1)]
        if self.fat:
            fx = [x] + [x + k * (LG.PITCH + v) for k in (-1, 1) for v in (-self.fat / 2, self.fat / 2)] + fx[1:]
            return fx, [e + s * (v + q) for v in LG.GND_VIAS_X for q in (-self.fat / 2, self.fat / 2)] + [e + s * v for v in (0, -FLANGE_T, 0.3, LG.PIN_LEN, LG.PAD_LEN - t, LG.PAD_LEN + u, LG.PAD_LEN + LG.TAPER)]
        edge = (0.3 + t, 0.3 - u) if self.more[1] else (0.3,)           # a strip that starts there: its width counts
        return fx, [e + s * v for v in (0, -FLANGE_T, *edge, LG.PIN_LEN, LG.PAD_LEN - t, LG.PAD_LEN + u, LG.PAD_LEN + LG.TAPER)]

    # ---- a run
    def file(self, n):
        return os.path.join(RAW, "%s_%s_p%s.npz" % (self.name, self.key(), n))

    def run(self, n, threads=12, f_max=None, end=None, nrts=None, dry=False):
        from CSXCAD import ContinuousStructure
        from openEMS import openEMS
        # A jack on the board rings at 11.3 GHz with a Q of about 20: a pulse that ends at 8.5 GHz leaves that alone. What still goes on
        # when a run is stopped is faded out over its last fifth.
        f_max, end = f_max or (8.5e9 if self.jack else 10e9), end or (1e-4 if self.jack else 3e-5)
        nrts = nrts or (14000 if self.jack else 45000)
        os.makedirs(RAW, exist_ok=True)
        sim = os.path.join(os.path.dirname(RAW), "tmp", "%s_p%s_%d" % (self.name, n, os.getpid()))
        shutil.rmtree(sim, ignore_errors=True)
        os.makedirs(sim)
        FDTD = openEMS(NrTS=nrts, EndCriteria=end)
        FDTD.SetGaussExcite(f_max / 2, f_max / 2, dc_free=True)
        FDTD.SetBoundaryCond(["PML_%d" % NPML] * 4 + ["PEC" if self.floor else "PML_%d" % NPML, "PML_%d" % NPML])
        CSX = ContinuousStructure()
        FDTD.SetCSX(CSX)
        ports, info = self.build(CSX, FDTD, n)
        if dry:
            CSX.Write2XML(os.path.join(sim, "geom.xml"))
            shutil.rmtree(sim, ignore_errors=True)
            return info
        t = time.time()
        FDTD.Run(sim, cleanup=True, numThreads=threads, verbose=0)
        f = np.arange(0.1e9, 10.001e9, 0.1e9) 
        out = dict(f=f)
        for p in os.listdir(sim):
            if p.startswith("port_"):
                q = os.path.join(sim, p)
                d = np.loadtxt(q, comments="%")
                d[:, 1:] *= np.clip(0.5 - 0.5 * np.cos(np.pi * (d[-1, 0] - d[:, 0]) / (0.2 * d[-1, 0])), 0, 1)[:, None] ** np.where(d[:, 0] > 0.8 * d[-1, 0], 1, 0)[:, None]
                np.savetxt(q, d, fmt="%.12g", delimiter="\t")
        for m, prt in ports.items():
            prt.CalcPort(sim, f)                                        # a line's own impedance is measured here
            if self.P[m]["kind"] != "pad":
                out["z%s" % m] = np.array(prt.Z_ref, complex) * np.ones(len(f))
                if getattr(prt, "beta", None) is not None:
                    out["beta%s" % m] = np.real(np.array(prt.beta, complex)) * np.ones(len(f))
            sg = -1 if self.P[m]["kind"] == "pad" else 1                # openEMS reads a lumped port from its stop to its start
            out["v%s" % m], out["i%s" % m] = sg * prt.uf_tot, sg * prt.if_tot
            if m == n:
                out["ut"], out["tt"] = np.asarray(prt.ut_tot).astype("f4"), np.asarray(prt.u_data.ui_time[0])
        info.update(seconds=round(time.time() - t), excite=n, name=self.name, key=self.key(), steps_ns=round(float(out["tt"][-1]) * 1e9, 2),
                    tail_db=round(float(20 * np.log10(np.abs(out["ut"][-40:]).max() / np.abs(out["ut"]).max() + 1e-12)), 1))
        out["info"] = json.dumps(info)
        np.savez_compressed(self.file(n), **out)
        shutil.rmtree(sim, ignore_errors=True)
        return info


import rfplan as RP                                                     # noqa: E402
import stack                                                            # noqa: E402
BOARD_H, LS_GAP = RP.H, stack.LINE_GAP


# ---- results
def solved(w, ports=None):
    """(f, S, z, driven): S[k, i, j] between w's ports in order, from the runs there are; the columns that were not driven are filled by
    reciprocity and, on a line's diagonal, by losslessness of the two-port it belongs to; between two of them S is not known (nan).
    z: each port's reference: 50 ohm at a pin, the line's own at a line or a coax."""
    names = list(ports or w.ports)
    runs = {n: dict(np.load(w.file(n))) for n in names if os.path.exists(w.file(n))}
    if not runs:
        raise FileNotFoundError("%s %s: not solved" % (w.name, w.key()))
    f = next(iter(runs.values()))["f"]
    z = {}
    for m in names:
        if w.P[m]["kind"] == "pad":
            z[m] = np.full(len(f), 50.0)
            continue
        # a line that is not driven runs on without end: v / i there is its impedance. Read in the run that sends most into it.
        q = [(np.median(np.abs(d["v%s" % m] / d["v%s" % n])[9:80]), n) for n, d in runs.items() if n != m]
        if q and max(q)[0] > 0.02:
            d = runs[max(q)[1]]
            z[m] = np.full(len(f), np.median(np.real(-d["v%s" % m] / d["i%s" % m])[9:80]))
        else:
            z[m] = np.full(len(f), 49.8 if m not in runs else np.median(np.real(runs[m]["z%s" % m])[9:80]))        # 49.8: proof.py
    n = len(names)
    drv = [j for j, m in enumerate(names) if m in runs]
    und = [j for j in range(n) if j not in drv]
    A, Bw = np.zeros((len(f), n, len(drv)), complex), np.zeros((len(f), n, len(drv)), complex)
    for c, j in enumerate(drv):
        d = runs[names[j]]
        a0 = (d["v%s" % names[j]] + z[names[j]] * d["i%s" % names[j]]) / 2 / np.sqrt(z[names[j]])
        for i, m in enumerate(names):
            A[:, i, c] = (d["v%s" % m] + z[m] * d["i%s" % m]) / 2 / np.sqrt(z[m]) / a0
            Bw[:, i, c] = (d["v%s" % m] - z[m] * d["i%s" % m]) / 2 / np.sqrt(z[m]) / a0
    # Lines side by side go on coupling outside the window, where they run into the absorber: a wave comes back in at the neighbour's
    # port (its size is the pair's backward coupling, whatever the frequency). So S is B / A, not B: what came in at a line that no
    # run drives is taken off by way of that line's own column, which reciprocity gives.
    S = np.full((len(f), n, n), np.nan, complex)
    S[:, :, drv] = Bw
    net = [w.P[m]["net"] for m in names]
    for _ in range(4):
        for j in und:
            S[:, j, j] = 0
            for i in drv:
                S[:, i, j] = S[:, j, i]
            own = [i for i in drv if net[i] == net[j]] or [i for i in drv if w.P[names[i]]["kind"] == "coax"]
            if own and w.P[names[j]]["kind"] == "line":                 # a line's own reflection: that of a two-port without loss
                i = own[0]
                S[:, j, j] = -np.conj(S[:, i, i]) * S[:, j, i] / np.conj(S[:, j, i])
        U = S[:, :, und]
        S[:, :, drv] = np.linalg.solve(A[:, drv, :].transpose(0, 2, 1), (Bw - np.where(np.isnan(U), 0, U) @ A[:, und, :]).transpose(0, 2, 1)).transpose(0, 2, 1)
    for i in und:
        for j in und:
            if i != j:
                S[:, i, j] = np.nan
    driven = [m in runs for m in names]
    return f, S, np.array([z[n] for n in names]).T, driven
