"""deck.py - SPICE decks from KiCad's netlist and the board's copper. A deck names parts and nets; what they are and where they go
comes from the files, so a wrong connection in the design is in the simulation too. A part without a model here stops the run.

    d = Deck("the shift registers' clock")
    d.copper("SR_CLK")                     # its tracks and vias as inductance and capacitance; each pad is a node of its own
    d.parts("SR_CLK", "SR_CLK_MCU")        # every resistor, capacitor and diode that touches these nets
    d.add("Vin %s 0 PULSE(...)" % d.pin("U1", 18))
    r = d.tran(1e-10, 1e-6)                # -> {node: volts}, with "time"

SPICE_NETLIST and SPICE_BOARD name frozen copies; without them hardware/ is read as it is.
"""
import json
import math
import os
import re
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.join(ROOT, "tools")]
import sexp                                                             # noqa: E402

NETLIST = os.environ.get("SPICE_NETLIST") or os.path.join(ROOT, "hardware", "checks", "netlist.net")
BOARD = os.environ.get("SPICE_BOARD") or os.path.join(ROOT, "hardware", "BenchRF.kicad_pcb")
OUT = os.path.join(HERE, "out")
GND = ("GND",)
Z = {"F.Cu": 0.0, "In1.Cu": 0.23, "In2.Cu": 0.64, "In3.Cu": 0.86, "In4.Cu": 1.27, "B.Cu": 1.52}    # gen/stack.py, mm down


# ---- the netlist
def read_netlist(path=NETLIST):
    t = sexp.parse(open(path).read())
    t = t[0] if isinstance(t[0], list) else t
    comps, nets = {}, {}
    for c in sexp.kids(sexp.kid(t, "components"), "comp"):
        comps[sexp.val(sexp.kid(c, "ref"))] = dict(value=sexp.val(sexp.kid(c, "value")), pins={})
    for n in sexp.kids(sexp.kid(t, "nets"), "net"):
        name = sexp.val(sexp.kid(n, "name")).lstrip("/")
        for k in sexp.kids(n, "node"):
            r, p = sexp.val(sexp.kid(k, "ref")), sexp.val(sexp.kid(k, "pin"))
            comps[r]["pins"][p] = name
            nets.setdefault(name, []).append((r, p))
    return comps, nets


# ---- models of the two-pin parts. C: farads, ESR, ESL, and what is left at the DC it works at
# ESL and ESR of 0402 and 0603 ceramic parts: 0.4 and 0.6 nH mounted, 10 to 30 mohm: estimates (guide/simulation: 0402 about 0.3 nH, 0.2 to 0.5).
# "left": the share of the marked value at 3.3 V (5 V for the 1u and 4u7 on VBUS): estimates from the makers' usual X5R and X7R curves
C_MODEL = {
    "15p": (15e-12, .1, .4e-9, 1), "100p": (100e-12, .1, .4e-9, 1), "150p": (150e-12, .1, .4e-9, 1), "330p": (330e-12, .05, .4e-9, 1),
    "1n": (1e-9, .1, .4e-9, 1), "6n8": (6.8e-9, .05, .4e-9, 1), "10n": (10e-9, .05, .4e-9, 1), "10n 50V": (10e-9, .05, .4e-9, 1),
    "47n": (47e-9, .03, .4e-9, 1), "100n": (100e-9, .03, .4e-9, .92), "1u": (1e-6, .02, .4e-9, .75), "4u7": (4.7e-6, .01, .4e-9, .5),
    "10u": (10e-6, .008, .6e-9, .8),
}
D_MODEL = {
    # M7: 1.1 V at most at 1 A (its data sheet), 0.93 typical; n and Is fitted to 0.93 V at 1 A and an estimated 0.45 V at 25 uA (25 C)
    "M7": (".model DM7 D(Is=6e-9 N=1.9 Rs=0.03 Cjo=30p Tt=4u BV=1000)", "DM7"),
    # B5819W: 0.6 V at most at 1 A, 0.9 at 3 A; 1 mA at most of leakage at 40 V. Typical est.: 0.33 V at 0.1 A, 0.45 at 1 A; 110 pF
    "B5819W": (".model DB5819 D(Is=2e-6 N=1.08 Rs=0.08 Cjo=110p BV=40)", "DB5819"),
    # ESD103-B1: 21 V trigger, 20 V at 1 A, 1.8 ohm; 0.13 pF. Drawn as a clamp in each direction (no snap-back below 20 V)
    "ESD103-B1": (".model DESD D(Is=1e-15 N=1 Rs=0.9 BV=20 IBV=1m Cjo=0.26p)", "DESD"),
    # PESD5V0R1BSF: 6 V at least at 1 mA, 10 typical; 0.45 ohm; 0.1 pF
    "PESD5V0R1BSF": (".model DPESD D(Is=1e-15 N=1 Rs=0.225 BV=9.3 IBV=1m Cjo=0.2p)", "DPESD"),
}
MUL = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "R": 1.0, "k": 1e3, "M": 1e6}


def ohms(v):
    m = re.fullmatch(r"(\d+)([RkM])(\d*)( 0\.1%)?", v)
    if not m:
        raise SystemExit("no model for the resistor value %r: add it to deck.py" % v)
    return float("%s.%s" % (m[1], m[3] or "0")) * MUL[m[2]]


def san(n):
    return "0" if n in GND else re.sub(r"[^A-Za-z0-9_]", "_", n)



def at(pts, x, y, layer):
    return next((i for i, (px, py, pl) in enumerate(pts) if pl == layer and math.hypot(px - x, py - y) < 0.06), None)


def gap(a0, a1, b0, b1):
    """The distance between two straight pieces' middle lines."""
    def off(p, q0, q1):
        dx, dy = q1[0] - q0[0], q1[1] - q0[1]
        t = min(1.0, max(0.0, ((p[0] - q0[0]) * dx + (p[1] - q0[1]) * dy) / max(dx * dx + dy * dy, 1e-12)))
        return math.hypot(p[0] - q0[0] - t * dx, p[1] - q0[1] - t * dy)

    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    if side(a0, a1, b0) * side(a0, a1, b1) < 0 and side(b0, b1, a0) * side(b0, b1, a1) < 0:
        return 0.0
    return min(off(a0, b0, b1), off(a1, b0, b1), off(b0, a0, a1), off(b1, a0, a1))

class Copper:
    """The laid nets as graphs: extract.py's tracks cut where another joins them."""

    def __init__(self, board=BOARD):
        js = os.path.join(OUT, "board.json")
        if not os.path.exists(js) or os.path.getmtime(js) < os.path.getmtime(board) or json.load(open(js))["board"] != board:
            os.makedirs(OUT, exist_ok=True)
            import kienv
            subprocess.run(kienv.python() + [os.path.join(HERE, "extract.py"), board, js], check=True, stdout=subprocess.DEVNULL)
        self.nets = json.load(open(js))["nets"]
        self.lines = [r for r in json.load(open(os.path.join(HERE, "lines.json"))) if "gap" not in r]
        self.pairs = [r for r in json.load(open(os.path.join(HERE, "lines.json"))) if "gap" in r]

    def line(self, layer, w):
        return min((r for r in self.lines if r["layer"] == layer), key=lambda r: abs(r["w"] - w))

    def graph(self, net):
        """-> edges [(node, node, 'track', layer, w, mm) or (node, node, 'via', mm, None, None)], pads {(ref, num): node}"""
        n = self.nets[net]
        pts, parent = [], []

        def find(i):
            while parent[i] != i:
                i = parent[i]
            return i

        def point(x, y, layer):
            for i, (px, py, pl) in enumerate(pts):
                if pl == layer and math.hypot(px - x, py - y) < 0.06:
                    return i
            pts.append((x, y, layer))
            parent.append(len(pts) - 1)
            return len(pts) - 1

        for t in n["tracks"]:
            point(*t["a"], t["layer"]), point(*t["b"], t["layer"])
        edges = []
        for v in n["vias"]:
            used = sorted({l for (x, y, l) in pts if math.hypot(x - v["at"][0], y - v["at"][1]) < v["d"] / 2}
                          | {t["layer"] for t in n["tracks"] if gap(v["at"], v["at"], t["a"], t["b"]) < (v["d"] + t["w"]) / 2 - 0.005}, key=Z.get)
            for l in used:
                i = point(*v["at"], l)
                for j, (x, y, pl) in enumerate(list(pts)):
                    if pl == l and j != i and math.hypot(x - v["at"][0], y - v["at"][1]) < v["d"] / 2:
                        parent[find(j)] = find(i)
            for a, b in zip(used, used[1:]):
                edges.append((point(*v["at"], a), point(*v["at"], b), "via", Z[b] - Z[a], None, None))
        pads = {}
        for p in n["pads"]:
            hx, hy = p["size"][0] / 2 + 0.02, p["size"][1] / 2 + 0.02
            for l in p["layers"]:
                inside = [j for j, (x, y, pl) in enumerate(pts) if pl == l and abs(x - p["at"][0]) <= hx and abs(y - p["at"][1]) <= hy]
                if inside:
                    for j in inside[1:]:
                        parent[find(j)] = find(inside[0])
                    pads.setdefault((p["ref"], p["num"]), inside[0])
        # a pad that a track only passes over, without an end inside it
        for t in n["tracks"]:
            (ax, ay), (bx, by) = t["a"], t["b"]
            L = math.hypot(bx - ax, by - ay)
            if L < 1e-6:
                continue
            on = [(0.0, point(ax, ay, t["layer"])), (L, point(bx, by, t["layer"]))]
            for j, (x, y, pl) in enumerate(list(pts)):
                if pl != t["layer"]:
                    continue
                s = ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / L
                d = abs((x - ax) * (by - ay) - (y - ay) * (bx - ax)) / L
                if 0.03 < s < L - 0.03 and d < t["w"] / 2:
                    on.append((s, j))
            on.sort()
            for (s0, i), (s1, j) in zip(on, on[1:]):
                if s1 - s0 < 1e-3:                      # one place: as a piece of 1e-14 mm its resistance would ruin the matrix
                    parent[find(j)] = find(i)
                elif i != j:
                    edges.append((i, j, "track", t["layer"], t["w"], s1 - s0))
        # copper that touches without an end of the one on the other's middle: two ends side by side, a track along a via's edge
        things = [(t["layer"], t["a"], t["b"], t["w"] / 2) for t in n["tracks"]]
        things += [(l, v["at"], v["at"], v["d"] / 2) for v in n["vias"] for l in sorted({t["layer"] for t in n["tracks"]}) if at(pts, *v["at"], l) is not None]
        while True:
            group = list(range(len(pts)))

            def of(i):
                while group[i] != i:
                    i = group[i]
                return i
            for i in range(len(pts)):
                group[of(i)] = of(find(i))
            for e in edges:
                group[of(e[0])] = of(e[1])
            best = None
            for i, (la, a0, a1, ra) in enumerate(things):
                for lb, b0, b1, rb in things[:i]:
                    if la != lb or gap(a0, a1, b0, b1) > ra + rb - 0.005:
                        continue
                    for q in (a0, a1):
                        for r in (b0, b1):
                            j, k = at(pts, *q, la), at(pts, *r, la)
                            if of(j) != of(k) and (best is None or math.dist(q, r) < best[0]):
                                best = (math.dist(q, r), j, k, la, 2 * min(ra, rb))
            if best is None:
                break
            edges.append((best[1], best[2], "track", best[3], best[4], max(best[0], 1e-3)))
        edges = [(find(e[0]), find(e[1])) + e[2:] for e in edges]
        edges = [e for e in edges if e[0] != e[1]]
        pads = {k: find(v) for k, v in pads.items()}
        missing = {(p["ref"], p["num"]) for p in n["pads"]} - set(pads)
        # everything in one piece?
        comp = {}
        adj = {}
        for e in edges:
            adj.setdefault(e[0], []).append(e[1]), adj.setdefault(e[1], []).append(e[0])
        start = next(iter(pads.values()))
        todo, seen = [start], {start}
        while todo:
            for j in adj.get(todo.pop(), []):
                if j not in seen:
                    seen.add(j), todo.append(j)
        loose = {k for k, v in pads.items() if v not in seen}
        if missing or loose:
            raise SystemExit("%s: the copper does not join %s" % (net, sorted(missing | loose)))
        del comp
        return edges, pads

    def far(self, net, start):
        """Millimetres of copper from one pad to every other."""
        edges, pads = self.graph(net)
        adj = {}
        for e in edges:
            mm = e[5] if e[2] == "track" else e[3]
            adj.setdefault(e[0], []).append((e[1], mm)), adj.setdefault(e[1], []).append((e[0], mm))
        d, todo = {pads[start]: 0.0}, [pads[start]]
        while todo:
            i = todo.pop(0)
            for j, mm in adj.get(i, []):
                if j not in d or d[j] > d[i] + mm:
                    d[j] = d[i] + mm
                    todo.append(j)
        return {k: round(d[v], 1) for k, v in pads.items()}


_copper = None
_net = {}


def copper():
    global _copper
    _copper = _copper or Copper()
    return _copper


class Deck:
    def __init__(self, title, values=None, tol=None):
        if NETLIST not in _net:
            _net[NETLIST] = read_netlist()
        self.comps, self.nets = _net[NETLIST]
        self.comps = json.loads(json.dumps(self.comps))
        for r, v in (values or {}).items():             # what a planned change makes of it
            self.comps[r]["value"] = v
        self.tol = tol or {}                            # {ref: factor}
        self.title, self.l, self.laid, self.done, self.models = title, [], {}, set(), set()

    def add(self, *lines):
        for x in lines:
            self.l += [y for y in x.split("\n") if y.strip()]
        return self

    def pin(self, ref, num):
        net = self.comps[ref]["pins"][str(num)]
        if net in self.laid:
            return "%s__%d" % (san(net), self.laid[net][(ref, str(num))])
        return san(net)

    def ref_of(self, net, start):
        """The pins on a net whose part begins with these letters."""
        return [(r, p) for r, p in self.nets[net] if re.match(start + r"\d", r)]

    def copper(self, net, longest=4.0):
        """The net's tracks and vias. Across each inductance a resistor of its reactance at 10 GHz: lossless, the shortest pieces ring at tens of
        GHz, no edge here excites that, and the solver would follow it with picosecond steps (83,000 for 100 ns; the results agree to 0.02 V)."""
        edges, pads = copper().graph(net)
        self.laid[net] = pads
        s, k = san(net), 0
        for e in edges:
            a, b = "%s__%d" % (s, e[0]), "%s__%d" % (s, e[1])
            if e[2] == "via":                           # an isolated barrel's formula, and 0.3 pF through the planes' openings: estimates
                h = max(e[3], 0.05)
                nH = 0.2 * h * (math.log(4 * h / 0.25) + 1)
                # 5 mohm at least in every piece: nothing beside 60 ohm, and with less the DC solution loses its digits
                self.add("Lv_%s_%d %s %s_v%d_m %.4gn" % (s, k, a, s, k, max(nH, .02)), "Rv_%s_%d %s_v%d_m %s 5m" % (s, k, s, k, b),
                         "Rw_%s_%d %s %s %.4g" % (s, k, a, b, 62.8 * max(nH, .02)),
                         "Cv_%s_%d %s 0 %.4gp" % (s, k, a, .3 * h / 1.5))
                k += 1
                continue
            r = copper().line(e[3], e[4])
            n = max(1, math.ceil(e[5] / longest))
            mm, p = e[5] / n, a
            for i in range(n):
                q = b if i == n - 1 else "%s_x%d_%d" % (s, k, i)
                self.add("Rt_%s_%d_%d %s %s_m %.4g" % (s, k, i, p, "%s_y%d_%d" % (s, k, i), max(r["R_100M_ohm_mm"] * mm, .005)),
                         "Lt_%s_%d_%d %s_m %s %.4gn" % (s, k, i, "%s_y%d_%d" % (s, k, i), q, r["L_nH_mm"] * mm),
                         "Rd_%s_%d_%d %s_m %s %.4g" % (s, k, i, "%s_y%d_%d" % (s, k, i), q, 62.8 * r["L_nH_mm"] * mm),
                         "Ct_%s_%d_%d %s 0 %.4gp" % (s, k, i, p, r["C_pF_mm"] * mm / 2),
                         "Cu_%s_%d_%d %s 0 %.4gp" % (s, k, i, q, r["C_pF_mm"] * mm / 2))
                p = q
            k += 1
        return self

    def lumped(self, net):
        """The same net as one capacitance: farads."""
        c = 0
        for t in copper().nets[net]["tracks"]:
            c += copper().line(t["layer"], t["w"])["C_pF_mm"] * t["length"]
        return (c + 0.3 * len(copper().nets[net]["vias"])) * 1e-12

    def model(self, text):
        if text not in self.models:
            self.models.add(text)
            self.add(text)

    def part(self, ref, simple=False):
        """One resistor, resistor array, capacitor or diode."""
        if ref in self.done:
            return self
        self.done.add(ref)
        c = self.comps[ref]
        v, k, f = c["value"], re.match(r"[A-Z]+", ref)[0], self.tol.get(ref, 1.0)
        if k == "R":
            self.add("R%s %s %s %.6g" % (ref, self.pin(ref, 1), self.pin(ref, 2), ohms(v) * f))
        elif k == "RN":
            if v != "4x10k":
                raise SystemExit("no model for %s %s" % (ref, v))
            for i in range(1, 5):
                self.add("R%s_%d %s %s %.6g" % (ref, i, self.pin(ref, i), self.pin(ref, 9 - i), 1e4 * f))
        elif k == "C":
            if v not in C_MODEL:
                raise SystemExit("no model for the capacitor value %r: add it to deck.py" % v)
            far, esr, esl, left = C_MODEL[v]
            a, b = self.pin(ref, 1), self.pin(ref, 2)
            if simple:
                self.add("C%s %s %s %.6g" % (ref, a, b, far * left * f))
            else:
                self.add("C%s %s %s_1 %.6g" % (ref, a, ref, far * left * f), "R%s_e %s_1 %s_2 %.4g" % (ref, ref, ref, esr),
                         "L%s_e %s_2 %s %.4g" % (ref, ref, b, esl))
        elif k == "D" and v in D_MODEL:
            text, m = D_MODEL[v]
            self.model(text)
            a, b = self.pin(ref, 1), self.pin(ref, 2)
            if v in ("M7", "B5819W"):
                self.add("D%s %s %s %s" % (ref, b, a, m))           # pin 1 is the cathode
            else:
                self.add("D%s_a %s %s_m %s" % (ref, a, ref, m), "D%s_b %s %s_m %s" % (ref, b, ref, m), "R%s_m %s_m 0 1e12" % (ref, ref))
        else:
            raise SystemExit("no model for %s, %s: add it to deck.py or leave its net out" % (ref, v))
        return self

    def parts(self, *nets, simple=False, but=()):
        for n in nets:
            for r, _ in self.nets[n]:
                if re.match(r"(R|C|RN|D)\d", r) and r not in but and not (self.comps[r]["value"].startswith(("WS2812", "USBLC6"))):
                    self.part(r, simple)
        return self

    def run(self, *commands, options=""):
        import ngspice_lib as NG
        global _ng
        try:
            _ng
        except NameError:
            _ng = NG.Ngspice(compat=None)
        _ng.cmd("destroy all")
        _ng.cmd("remcirc")
        text = "\n".join(["* " + self.title] + self.l + [".options " + (options or "method=gear reltol=1e-3"), ".end"])
        self.text = text
        _ng.load(text)
        n0 = len(_ng.log)
        for c in commands:
            _ng.cmd(c)
        bad = [x for x in _ng.log[n0:] if re.search(r"error|aborted|singular|too small", x, re.I)]
        if bad:
            raise RuntimeError("%s: %s\n%s" % (self.title, "; ".join(bad[:4]), "\n".join(_ng.log[-12:])))
        return _ng

    def tran(self, step, stop, start=0, most=None, uic=False, options="", want=None):
        ng = self.run("tran %g %g %g %g%s" % (step, stop, start, most or step, " uic" if uic else ""), options=options)
        names = want or [v for v in ng.vectors() if not re.search(r"_x\d+_\d+$|_y\d+_\d+_m$|_v\d+_m$|#branch$|_[12]$", v)] + \
            [v for v in ng.vectors() if v.endswith("#branch") and v.startswith("v")]
        r = {}
        for v in set(names) | {"time"}:
            r[re.sub(r"^v\((.*)\)$", r"\1", v.lower()).replace("#branch", ".i")] = ng.vec(v.lower())
        return r

    def op(self, options=""):
        ng = self.run("op", options=options)
        return {re.sub(r"^v\((.*)\)$", r"\1", v.lower()).replace("#branch", ".i"): float(ng.vec(v)[0].real) for v in ng.vectors()}

    def level(self, net, volts, tol=0.02):
        """Stops the run unless every pad of a laid net stands at this voltage at DC: the check that found pieces of no length."""
        o = self.op()
        for (r, p), n in self.laid[net].items():
            v = o["%s__%d" % (san(net).lower(), n)]
            if abs(v - volts) > tol:
                raise RuntimeError("%s: %s.%s of %s stands at %.2f V and not at %.2f: the deck is wrong" % (self.title, r, p, net, v, volts))
        return self

    def ac(self, spec, want, options=""):
        ng = self.run("ac " + spec, options=options)
        return dict({"f": ng.vec("frequency").real}, **{v: ng.vec(v.lower()) for v in want})


def crossing(t, v, level, rising=True, n=0):
    """The n-th time v goes through a level."""
    s = (v[:-1] < level) & (v[1:] >= level) if rising else (v[:-1] > level) & (v[1:] <= level)
    k = np.nonzero(s)[0]
    if len(k) <= n:
        return float("nan")
    i = k[n]
    return float(t[i] + (level - v[i]) * (t[i + 1] - t[i]) / (v[i + 1] - v[i]))
