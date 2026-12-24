#!/usr/bin/env python3
"""The gate before an order: the routed board's own copper, measured, then every route's loss and match from it.

    ~/.local/micromamba/envs/em/bin/python sim/aslaid/cascade.py         prints both, writes routes.json; exits 1 on a finding

1. Every RF line as laid: its width, its length against the plan's, the ground plane under it, the ground vias along it and round
   each of its own vias. The pour's gap beside it: tools/ground_check.py.
2. What leaks between two routes that are on together: the lines side by side and the vias near each other, as laid, with the
   solved figures of windows.py, each piece's part added as if all were in phase, less the loss on the way in and out.
3. The 32 routes: launch, blocking capacitor and diode, lines, vias and switches chained as S-parameters. A switch's
   reflections have the data sheet's typical size and an unknown phase, so each route is drawn 400 times (draws a passive part
   cannot be are thrown out and drawn again): the middle and the 95th of 100 are given. "With the largest losses" takes the data
   sheet's largest loss for every switch and 1.2 times the line's, and again the 95th of 100. It is no bound: one draw in twenty
   is worse, and the reflections are typical ones.

Measured by nothing: the switches' figures are pSemi's (DOC-75785-5, Table 3), the rest is solved or marked est.
"""
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
for d in ("gen", "tools", "sim/em_lib"):
    sys.path.insert(0, os.path.join(ROOT, d))
import board_geom                                                       # noqa: E402
import launch_geom as LG                                                # noqa: E402
import rfplan as RP                                                     # noqa: E402
import stack                                                            # noqa: E402
from shapely.geometry import LineString, Point, box                     # noqa: E402
from shapely.ops import unary_union                                     # noqa: E402

PCB = os.path.join(ROOT, "hardware", "BenchRF.kicad_pcb")
FREQS = (1e9, 3e9, 6e9)
BANDS = (0.1e9, 1e9, 2e9, 4e9, 6e9)                     # the data sheet's rows end here: 10-100 MHz, to 1, 2, 4, 6 GHz
# by throw: typical loss, largest loss, return loss at the throw, at the common (typical), one figure a band
SWITCH = {"RF1": ((0.7, 0.8, 0.9, 0.9, 1.1), (0.9, 1.0, 1.2, 1.5, 1.9), (25, 24, 24, 21, 26), (25, 23, 24, 23, 24)),
          "RF2": ((0.8, 0.9, 0.9, 1.0, 1.3), (1.0, 1.1, 1.3, 1.6, 2.3), (24, 23, 20, 18, 15), (24, 23, 21, 19, 20)),
          "RF3": ((0.8, 0.9, 1.0, 1.1, 1.2), (1.0, 1.1, 1.3, 1.7, 2.2), (24, 23, 18, 15, 12), (24, 23, 19, 16, 13)),
          "RF4": ((0.9, 1.1, 1.2, 1.3, 1.4), (1.1, 1.3, 1.6, 1.9, 2.2), (24, 23, 17, 15, 16), (24, 22, 18, 16, 17))}
for a, b in (("RF8", "RF1"), ("RF7", "RF2"), ("RF6", "RF3"), ("RF5", "RF4")):
    SWITCH[a] = SWITCH[b]
C_DIODE = (0.13e-12, 0.20e-12)                          # ESD103-B1-02EL: typical, largest
DRAWS = 400


# ---- the copper
def audit(B):
    bad, rows = [], []
    planes = {l: unary_union([g for (L, n, g) in B.items["fills"] if L == l and n == "GND"]) for l in ("In1.Cu", "In4.Cu", "F.Cu", "B.Cu")}
    gnd = [(v[0], v[1]) for v in B.items["vias"] if v[4] == "GND"] + [p[7] for p in B.items["pads"] if p[2] == "GND" and p[5]]
    G = np.array(gnd)
    edge = [box(x - LG.VOID_W / 2 - 0.01, y0, x + LG.VOID_W / 2 + 0.01, y1) for x, y0, y1 in
            [(RP.PORT_X[j], -1, LG.VOID_LEN + 0.01) for j in RP.PORT_X] + [(x, RP.H - LG.VOID_LEN - 0.01, RP.H + 1) for x in RP.SOUTH_X.values()]]
    for name, x, Y in [("B%d" % j, x, lambda d: d) for j, x in RP.PORT_X.items()] + [(n, x, lambda d: RP.H - d) for n, x in RP.SOUTH_X.items()]:
        edge += [box(x + a, min(Y(b), Y(d)), x + c, max(Y(b), Y(d))).buffer(0.01) for a, b, c, d in LG.group(name)]
    edge += [box(x + q[0], q[1], x + q[2], q[3]).buffer(0.01) for q, x in ((LG.bleed(j)[1], x) for j, x in RP.PORT_X.items())]
    edge = unary_union(edge)                            # where In1 is open on purpose: the launches, the parts behind each jack, the 10 k
    board_len = {}
    by_net = {}
    for ln in RP.LINES:
        by_net.setdefault(RP.NET_OF.get(ln.net, ln.net), []).append(ln)
    for net, lines in sorted(by_net.items()):
        tr = [t for t in B.items["tracks"] if t[1] == net]
        want = sum(RP.length(l) for l in lines)
        # planned segments are laid first and whole; anything else on the net is the router's own (a tap)
        rf = [t for t in tr if abs(t[6] - stack.LINE_W) < 1e-3]
        L = sum(math.hypot(t[4] - t[2], t[5] - t[3]) for t in rf)
        board_len[net] = L
        thin = sum(math.hypot(t[4] - t[2], t[5] - t[3]) for t in tr if abs(t[6] - stack.LINE_W) >= 1e-3)
        if thin > 0.5:
            bad.append("%s: %.1f mm of thin track hangs on the line" % (net, thin))
        if abs(L - want) > 0.05:
            bad.append("%s: %.2f mm on the board, %.2f in the plan" % (net, L, want))
        least_cover, most_gap, far = 1.0, 0.0, 0.0
        for (lay, n, xa, ya, xb, yb, w) in rf:
            s = LineString([(xa, ya), (xb, yb)])
            ref = planes["In1.Cu" if lay == "F.Cu" else "In4.Cu"]
            under = s.buffer(0.5, cap_style=2).difference(edge)          # the field's foot: the line and 1.6 times its height beside it
            if under.area > 0.05:
                holes = under.difference(ref)
                # a via's antipad at the line's own end is part of the via (solved with it)
                holes = holes.difference(unary_union([Point(v[0], v[1]).buffer(0.6) for v in B.items["vias"] if v[4] == net] or [Point(0, -99)]))
                least_cover = min(least_cover, 1 - holes.area / under.area)
            for k in range(int(s.length / 0.5) + 1):
                p = s.interpolate(min(s.length, 0.5 * k))
                if edge.contains(p):
                    continue
                d = np.sort(np.hypot(G[:, 0] - p.x, G[:, 1] - p.y))[1]   # the second nearest: one on each side, or two on one
                far = max(far, d)
        nv = []
        for v in B.items["vias"]:
            if v[4] == net and any(math.dist((v[0], v[1]), q) < 0.01 for l in lines for q in l.vias):
                nv.append(int((np.hypot(G[:, 0] - v[0], G[:, 1] - v[1]) < 1.15).sum()))
        rows.append((net, L, least_cover, far, nv))
        if least_cover < 0.90:
            bad.append("%s: only %.0f %% of the ground under it" % (net, 100 * least_cover))
        if far > 3.5:                                       # an eighth of a wave at 6 GHz
            bad.append("%s: a place %.1f mm from its second nearest ground via" % (net, far))
        if nv and min(nv) < 2:
            bad.append("%s: a via with %d ground vias within 1.15 mm" % (net, min(nv)))
    return board_len, rows, bad


# ---- between routes
# as laid (windows.py on the board of 2026-12-23): two lines 1.3 mm apart with ground vias between them, at the far end, a mm
# at 6 GHz, in proportion to the frequency; the near end; two signal vias 1.3 mm apart at 6 GHz, less the lines in the window
FAR_MM, NEAR, PITCH = 0.00144, 0.0052, 1.3
VIA_VIA = 0.0145
TARGET = {1e9: 60.0, 6e9: 45.0}                         # PLAN.md, section 7
TWO_OFF = {1e9: 2 * 45.0, 6e9: 2 * 29.0}                # any other way passes two open switches: the data sheet's least, the nearest throw


def leaks(B, lens):
    N = RP.by_net()
    segs = {}
    for lay, n, xa, ya, xb, yb, w in B.items["tracks"]:
        if abs(w - stack.LINE_W) < 1e-3 and n in N:
            segs.setdefault(n, []).append((lay, xa, ya, xb, yb))

    def pair(n, m):
        """(mm side by side reduced to a pitch of 1.3, the vias' part at 6 GHz)"""
        mm = v = 0.0
        for l, xa, ya, xb, yb in segs.get(n, ()):
            La = math.hypot(xb - xa, yb - ya)
            if La < 0.3:
                continue
            ux, uy = (xb - xa) / La, (yb - ya) / La
            for k, xc, yc, xd, yd in segs.get(m, ()):
                Lb = math.hypot(xd - xc, yd - yc)
                if k != l or Lb < 0.3 or abs(ux * (yd - yc) - uy * (xd - xc)) > 0.05 * Lb:
                    continue
                s1, s2 = sorted(((xc - xa) * ux + (yc - ya) * uy, (xd - xa) * ux + (yd - ya) * uy))
                p = abs((xc - xa) * uy - (yc - ya) * ux)
                o = min(La, s2) - max(0.0, s1)
                if o > 0 and p < 4.0:
                    mm += o * (PITCH / max(p, 1.0)) ** 3     # est.: the cube of the distance over a near ground
        for a in N[n].vias:
            for b in N[m].vias:
                d = math.dist(a, b)
                if d < 5.0:
                    v += VIA_VIA * (PITCH / max(d, 1.0)) ** 2    # est.: the square
        return mm, v
    cache, out = {}, []
    R = [(i, j) for i in range(1, 5) for j in range(1, 9)]
    for x, (i, j) in enumerate(R):
        for (k, l) in R[x + 1:]:
            if i == k or j == l:
                continue
            for f in TARGET:
                tot = 0.0
                for n in RP.route(i, j)[0]:
                    for m in RP.route(k, l)[0]:
                        key = (n, m) if n < m else (m, n)
                        if key not in cache:
                            cache[key] = pair(*key)
                        mm, v = cache[key]
                        tot += (FAR_MM * mm + v) * f / 6e9
                tot += 2 * 10 ** (-TWO_OFF[f] / 20)     # two ways: this trunk's throw then that port's, and this port's then that trunk's
                # in at an instrument's jack, over at the bus, out at the other's: half of each route's loss, less at least
                lose = 0.5 * (RP.loss(i, j, f)[2] + RP.loss(k, l, f)[2])
                out.append((round(lose - 20 * math.log10(tot), 1), f, "I%d-B%d" % (i, j), "I%d-B%d" % (k, l)))
    return sorted(out)


# ---- S-parameters, (n, 2, 2) over the draws
def to_t(S):
    s11, s12, s21, s22 = S[:, 0, 0], S[:, 0, 1], S[:, 1, 0], S[:, 1, 1]
    T = np.empty_like(S)
    T[:, 0, 0], T[:, 0, 1] = (s12 * s21 - s11 * s22) / s21, s11 / s21
    T[:, 1, 0], T[:, 1, 1] = -s22 / s21, 1 / s21
    return T


def of_t(T):
    S = np.empty_like(T)
    S[:, 0, 0], S[:, 0, 1] = T[:, 0, 1] / T[:, 1, 1], T[:, 0, 0] - T[:, 0, 1] * T[:, 1, 0] / T[:, 1, 1]
    S[:, 1, 0], S[:, 1, 1] = 1 / T[:, 1, 1], -T[:, 1, 0] / T[:, 1, 1]
    return S


def const(a, b, c, d):
    return np.broadcast_to(np.array([[a, b], [c, d]], complex), (DRAWS, 2, 2)).copy()


def line(mm, f, scale=1.0):
    z = stack.LINE_Z0
    a = np.interp(f, sorted(stack.LINE_LOSS), [stack.LINE_LOSS[k] for k in sorted(stack.LINE_LOSS)]) * scale / 8.686
    E = stack.LINE_EEFF_AT
    g = a + 2j * math.pi * f * math.sqrt(np.interp(f, sorted(E), [E[k] for k in sorted(E)])) / 2.998e11
    r, e = (z - 50) / (z + 50), np.exp(-g * mm)
    d = 1 - r * r * e * e
    return const(r * (1 - e * e) / d, e * (1 - r * r) / d, e * (1 - r * r) / d, r * (1 - e * e) / d)


def shunt_c(c, f):
    y = 2j * math.pi * f * c * 50
    return const(-y / (2 + y), 2 / (2 + y), 2 / (2 + y), -y / (2 + y))


def switch(rf, f, rng, worst, common_first):
    k = next(i for i, b in enumerate(BANDS) if f <= b)
    t = SWITCH[rf]
    il = t[1 if worst else 0][k]
    r1, r2 = 10 ** (-t[2][k] / 20), 10 ** (-t[3][k] / 20)
    if common_first:
        r1, r2 = r2, r1
    S = np.empty((DRAWS, 2, 2), complex)
    todo = np.arange(DRAWS)
    while len(todo):                                    # no draw may give more than it takes: its largest singular value is 1 at most
        n = len(todo)
        S[todo, 0, 0] = r1 * np.exp(2j * math.pi * rng.random(n))
        S[todo, 1, 1] = r2 * np.exp(2j * math.pi * rng.random(n))
        S[todo, 0, 1] = S[todo, 1, 0] = 10 ** (-il / 20) * np.exp(2j * math.pi * rng.random(n))
        todo = todo[np.linalg.svd(S[todo], compute_uv=False)[:, 0] > 1.0]
    return S


def two_port(path):
    d = np.load(path)
    return d


LAUNCH = json.load(open(os.path.join(HERE, "launch.json")))   # launch_keep.py: sim/field's solve, with In1's strip at the edge
VIA = os.path.join(HERE, "via.json")
GROUP = json.load(open(os.path.join(HERE, "jack.json")))   # jack_group.py keep: the capacitor, the diode and the tap, solved


LAUNCH_MM = 5.5                                         # est.: the pad and the line up to the capacitor, at the line's loss: the launch is solved without loss


def launch(f, scale=1.0):
    """From the jack to the line."""
    s = [np.interp(f, LAUNCH["f"], LAUNCH[k + "_re"]) + 1j * np.interp(f, LAUNCH["f"], LAUNCH[k + "_im"]) for k in ("s11", "s21", "s22")]
    s[1] *= 10 ** (-LAUNCH_MM * scale * np.interp(f, sorted(stack.LINE_LOSS), [stack.LINE_LOSS[k] for k in sorted(stack.LINE_LOSS)]) / 20)
    return const(s[0], s[1], s[1], s[2])


def via(f):
    if os.path.exists(VIA):
        d = json.load(open(VIA))
        s = [np.interp(f, d["f"], d[k + "_re"]) + 1j * np.interp(f, d["f"], d[k + "_im"]) for k in ("s11", "s21", "s22")]
        return const(s[0], s[1], s[1], s[2])
    a = np.interp(f, [1e9, 6e9], [0.01, 0.07])          # est. until the via is solved
    return const(a, math.sqrt(1 - a * a), math.sqrt(1 - a * a), a)


def group(kind, f):
    """The parts behind a jack, from the jack's side to the switches' side, between the capacitor's two pads."""
    d = GROUP[kind]
    s = [np.interp(f, GROUP["f"], d[k + "_re"]) + 1j * np.interp(f, GROUP["f"], d[k + "_im"]) for k in ("s11", "s21", "s22")]
    return const(s[0], s[1], s[1], s[2])


COMMON_FIRST = {"M": False, "T": True, "X": True, "P": False, "E": True}


def route_s(i, j, f, lens, worst, rng):
    nets, sw = RP.route(i, j)
    N = RP.by_net()
    scale = 1.2 if worst else 1.0
    chain = [launch(f, scale), line(lens[nets[0]], f, scale), group("inst", f)]
    for k, net in enumerate(nets[1:-1]):
        parts = [line(lens[net] / (len(N[net].vias) + 1), f, scale)]
        for _ in N[net].vias:
            parts += [via(f), parts[0]]
        chain += parts
        if k < len(sw):
            s, w = sw[k]
            chain.append(switch(RP.throw_of(s, w), f, rng, worst, COMMON_FIRST[s[0]]))
    if worst:                                           # the solve has the typical diode
        chain.append(shunt_c(C_DIODE[1] - C_DIODE[0], f))
    chain += [group("board", f)[:, ::-1, ::-1], line(lens[nets[-1]], f, scale), launch(f, scale)[:, ::-1, ::-1]]
    T = to_t(chain[0])
    for c in chain[1:]:
        T = T @ to_t(c)
    return of_t(T)


def main():
    B = board_geom.Board(PCB)
    lens, rows, bad = audit(B)
    vias = [n for r in rows for n in r[4]]
    print("lines as laid: %d nets, %.0f mm; ground under each at least %.0f %%; second nearest ground via at most %.1f mm away; "
          "%d RF vias with %d to %d ground vias within 1.15 mm" % (len(rows), sum(r[1] for r in rows), 100 * min(r[2] for r in rows),
                                                                   max(r[3] for r in rows), len(vias), min(vias), max(vias)))
    for b in bad:
        print("  FINDING " + b)
    iso = {}
    for f, want in TARGET.items():
        L = [x for x in leaks(B, lens) if x[1] == f]
        iso["%g" % (f / 1e9)] = dict(worst=L[:6], under=sum(x[0] < want for x in L), pairs=len(L))
        print("between routes on together, at %g GHz: worst %.0f dB (%s with %s), middle %.0f dB; %d of %d pairs under the wanted %.0f dB"
              % (f / 1e9, L[0][0], L[0][2], L[0][3], L[len(L) // 2][0], sum(x[0] < want for x in L), len(L), want))
    rng = np.random.default_rng(1)
    out = []
    db = lambda x: 20 * np.log10(np.abs(x))                             # noqa: E731
    print("route    mm   vias  switches | loss, dB: middle / 95th of 100 / that with the largest losses at 1, 3, 6 GHz | return loss at the board's jack, 95th of 100")
    for i in range(1, 5):
        for j in range(1, 9):
            nets, sw = RP.route(i, j)
            r = dict(route="I%d-B%d" % (i, j), mm=round(sum(lens[n] for n in nets), 1), vias=sum(len(RP.by_net()[n].vias) for n in nets), switches=len(sw))
            for f in FREQS:
                S = route_s(i, j, f, lens, False, rng)
                W = route_s(i, j, f, lens, True, rng)
                g = "%g" % (f / 1e9)
                r["loss" + g] = [round(float(np.median(-db(S[:, 1, 0]))), 2), round(float(np.percentile(-db(S[:, 1, 0]), 95)), 2),
                                 round(float(np.percentile(-db(W[:, 1, 0]), 95)), 2)]
                r["rl" + g] = [round(float(np.median(-db(S[:, 1, 1]))), 1), round(float(np.percentile(-db(S[:, 1, 1]), 5)), 1)]
            out.append(r)
            print("%s %6.1f   %d     %d     | " % (r["route"], r["mm"], r["vias"], r["switches"])
                  + "   ".join("%5.2f /%5.2f /%5.2f" % tuple(r["loss" + g]) for g in ("1", "3", "6"))
                  + "  | " + "  ".join("%4.1f" % r["rl" + g][1] for g in ("1", "3", "6")))
    json.dump(dict(routes=out, findings=bad, isolation=iso, via="solved" if os.path.exists(VIA) else "est."), open(os.path.join(HERE, "routes.json"), "w"), indent=1)
    for g in ("1", "3", "6"):
        print("at %s GHz: loss %.1f to %.1f dB typical, %.1f for the 95th of 100 draws of the longest route with the largest losses; return loss at the board's jack %.0f dB in the middle, %.0f dB for the 95th of 100 on the worst route"
              % (g, min(r["loss" + g][0] for r in out), max(r["loss" + g][0] for r in out), max(r["loss" + g][2] for r in out),
                 np.median([r["rl" + g][0] for r in out]), min(r["rl" + g][1] for r in out)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
