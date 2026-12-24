# From CostasLink-FMC's gen/router.py on 2026-12-23 (itself from DroneChirp-ECP5, GPiBridge, ECP5-2ADC-2DAC and
# OWLternatingCurrent); unchanged but for the via class. Its layer map (F, In2, B, In3 routed; In1 and In4 ground) is this
# board's too: gen/stack.py.
"""A grid router with A* per connection, for a four-layer board whose In1 is
an unbroken ground plane: tracks go on F.Cu, In2.Cu and B.Cu (DroneChirp-ECP5: and In3.Cu, index 3; In1 and In4
are its two ground planes).

Adapted from the ECP5-2ADC-2DAC project's pcb/router.py.  Obstacles live in
reference-counted cell grids, one per (layer, width class): an obstacle of
radius R blocks every cell closer than R + clearance + half the track width,
so a track of that class is legal wherever its cells are free.  A net's own
pads and tracks are lifted out of the grids while it is routed, which lets a
track start inside its pad and join its own net anywhere.  Vias are through
vias and need a free cell on every routing layer in the via's class.

Grid pitch 0.1 mm, so the RP2354A's 0.4 mm pins sit on it.
"""
import heapq, math
import os
from array import array

PITCH = 0.1
RULE = 0.09                                    # the board's clearance rule (gen/project.py): what the self-test holds the grid to
import stack                                   # CostasLink-FMC: the layers and their uses are gen/stack.py's
LAYERS = list(stack.ROUTE)                       # six layers: F, In2, B, In3 (In1 and In4 ground); eight: F, In2, B,
NL = len(LAYERS)                                 # In5, In4 (In1, In3 and In6 ground): 0 F, 1 In2, 2 B keep their meaning
CLEAR = 0.13                                   # 0.15 mm tracks two cells of 0.15 mm apart; the board rule is 0.127 mm (gen/project.py)
# half widths: fine 0.127 mm, thin 0.15, mid 0.2, wide 0.4, via 0.45 mm pad
# half widths: fine 0.127 mm, thin 0.15, mid 0.2, mid2 0.3, wide 0.4, fat 0.8 (a track wider than its
# class's half width overlaps its neighbours: Response 8's first board routed 0.8 mm rails as "wide")
# DroneChirp-ECP5: "vin", the drone input's power path (gen/project.py's Power_VIN class), for the widening only: 1.5 mm
# and the class's 0.04 mm over the grid's clearance either side (routing.Router.cls_for), 1.58 mm
CLASSES = {"hair": 0.05, "fine": 0.0635, "thin": 0.075, "mid": 0.1, "mid2": 0.15, "wide": 0.2, "fat": 0.4, "vin": 0.8,
           "via": 0.24}        # the 0.45 mm pad's half and 0.015: a via's drill then keeps the 0.2 mm hole clearance from
                               # whatever it is laid beside (routing.HOLE_CLEAR), as copper laid beside a via does
CLS = ["hair", "fine", "thin", "mid", "mid2", "wide", "fat", "vin", "via"]
REGION = 40000                                 # a walled-in search smaller than this keeps its cells (rip-up)
VIA_COST = 40.0                                # about 4 mm of track
TURN_COST = 2.0
# per layer, the cost multiplier of (horizontal, vertical) steps: F.Cu free,
# In2 and B.Cu nudged toward one direction each so they cross cleanly
DIR_PENALTY = dict(stack.DIR_PENALTY)
GREEDY = 1.6          # the heuristic's weight on a search's second try (Grid.route)
VIA_APART = int(os.environ.get("BENCHRF_VIA_APART", "6"))   # steps of 0.1 mm or more between two vias of one path:
                      # holes 0.25 mm wide are then 0.35 mm apart
LAND_CHECK = False    # True: a via's landing cell must itself take the track on the layer it changes to. Off, because
                      # routing.lay() now narrows a wide track to the via's pad for its first step instead (the search
                      # had checked that cell for the via alone, 0.24 mm from its centre where a 0.8 mm bus needs 0.4:
                      # four clearance errors on build/trialX5). With the check on, a 0.8 mm bus could no longer come
                      # down beside any pad on the back, went round under a synthesizer on the open face, and took
                      # the places of that chip's vias (build/diagY1, 2026-11-27). The self-test turns it on.
GUIDE_OUT = 3.0       # a step's cost outside the guide (Grid.guide: the corridor along a pair's other leg)


NEAR = 5.0                                     # a step beside an RF line costs this many


def width_class(w):
    hw = w / 2.0
    for c in ("hair", "fine", "thin", "mid", "mid2", "wide", "fat", "vin"):
        if hw <= CLASSES[c] + 1e-6:
            return c
    raise ValueError("no width class for a %.2f mm track" % w)


class Grid:
    weight = 1.0        # the heuristic's weight on a first try: gen/copper.py raises it for the nets that cross the board
    def __init__(self, w, h, edge_clear=0.3, x0=0.0, y0=0.0):
        """A w x h mm grid whose cell (0, 0) is board point (x0, y0).  DroneChirp-ECP5: the board's frame is the pod's,
        and the digital region stands above its y = 0 (gen/outline.DIG_Y0, -80): every board coordinate goes through
        cell() and pos(), never a bare division by the pitch."""
        self.w, self.h = w, h
        self.x0, self.y0 = x0, y0
        self.nx, self.ny = int(round(w / PITCH)) + 1, int(round(h / PITCH)) + 1
        self.n = self.nx * self.ny
        self.g = {(L, c): array("H", bytes(2 * self.n)) for L in range(NL) for c in CLS}
        self.keep = {L: bytearray(self.n) for L in range(NL)}    # 1 = no track of any net
        self.novia = bytearray(self.n)
        self.near = {L: bytearray(self.n) for L in range(NL)}    # 1 = beside an RF line, where its ground strip belongs: dear, not forbidden
        # DroneChirp-ECP5: the pours, as an owner per cell and layer (a net's number, 0 none) rather than obstacle counts
        # in every class grid: the In3 +3V3 pour is some 600,000 cells, and every lift() and drop() of its net (each
        # join, each fan-out pad) added and took them all, seven classes over.  A search may not enter another net's
        # pour (its fill would back off round the track); its edge band is the fill's own to keep clear of.
        self.zone = {L: array("H", bytes(2 * self.n)) for L in range(NL)}
        # the board edge: copper keeps edge_clear from it (the edge bands only: a loop over every cell of the 80 x 236 mm
        # board, for each layer and class, took a minute)
        nx, ny = self.nx, self.ny
        for c in CLS:
            m = min(int(math.ceil((edge_clear + CLASSES[c]) / PITCH)), nx // 2, ny // 2)
            band = [j * nx + i for j in range(ny) for i in (list(range(m)) + list(range(nx - m, nx)))]
            band += [j * nx + i for j in list(range(m)) + list(range(ny - m, ny)) for i in range(m, nx - m)]
            for L in range(NL):
                a = self.g[(L, c)]
                for k in band:
                    a[k] += 1

    def cell(self, x, y):
        return (int(round((x - self.x0) / PITCH)), int(round((y - self.y0) / PITCH)))

    def k(self, x, y):
        i, j = self.cell(x, y)
        return j * self.nx + i

    def pos(self, k):
        return (self.x0 + (k % self.nx) * PITCH, self.y0 + (k // self.nx) * PITCH)

    def box(self, xa, ya, xb, yb):
        """The cell range (i0, j0, i1, j1) of a board rectangle, clamped to the grid (a search's bbox)."""
        i0, j0 = self.cell(min(xa, xb), min(ya, yb))
        i1, j1 = self.cell(max(xa, xb), max(ya, yb))
        return (max(0, i0), max(0, j0), min(self.nx - 1, i1), min(self.ny - 1, j1))

    # ---- obstacles --------------------------------------------------------
    def shape_cells(self, shape, r):
        """Cells within r of a shape: ("disc", x, y, rad) | ("rect", x, y, hw,
        hh, ang) | ("seg", x0, y0, x1, y1, hw)."""
        kind = shape[0]
        if kind == "disc":
            _, x, y, rad = shape
            return self._disc(x, y, rad + r)
        if kind == "seg":
            _, x0, y0, x1, y1, hw = shape
            L = math.hypot(x1 - x0, y1 - y0)
            n = max(1, int(L / (PITCH * 0.5)))
            out = set()
            for s in range(n + 1):
                t = s / float(n)
                out.update(self._disc(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, hw + r))
            return out
        _, x, y, hw, hh, ang = shape
        ca, sa = math.cos(math.radians(ang)), math.sin(math.radians(ang))
        rr = math.hypot(hw, hh) + r
        ci, cj = self.cell(x, y)
        n = int(math.ceil(rr / PITCH)) + 1
        out = []
        for di in range(-n, n + 1):
            i = ci + di
            if not (0 <= i < self.nx):
                continue
            for dj in range(-n, n + 1):
                j = cj + dj
                if not (0 <= j < self.ny):
                    continue
                dx, dy = self.x0 + i * PITCH - x, self.y0 + j * PITCH - y
                ux, uy = dx * ca + dy * sa, -dx * sa + dy * ca
                gx, gy = max(0.0, abs(ux) - hw), max(0.0, abs(uy) - hh)
                if gx * gx + gy * gy <= r * r + 1e-9:
                    out.append(j * self.nx + i)
        return out

    def _disc(self, x, y, r):
        ci, cj = self.cell(x, y)
        n = int(math.ceil(r / PITCH)) + 1
        out = []
        r2 = r * r + 1e-9
        for di in range(-n, n + 1):
            i = ci + di
            if not (0 <= i < self.nx):
                continue
            dx2 = (self.x0 + i * PITCH - x) ** 2
            for dj in range(-n, n + 1):
                j = cj + dj
                if 0 <= j < self.ny and dx2 + (self.y0 + j * PITCH - y) ** 2 <= r2:
                    out.append(j * self.nx + i)
        return out

    def obstacle(self, shape, layers, clear=CLEAR):
        """{(L, cls): cells} that `shape` on `layers` blocks for each class."""
        out = {}
        for c in CLS:
            cells = self.shape_cells(shape, clear + CLASSES[c])
            for L in layers:
                out[(L, c)] = cells
        return out

    # ---- negotiated congestion (CostasLink-FMC, 2026-11-26): the router's own copper as a soft, priced obstacle
    def nc_init(self):
        """Copper the router lays in this mode is 'soft': another net may cross it at a price (pres times the number of
        soft stamps on the cell, plus the cell's history), never a pad or planned copper, which stay hard. Rounds of
        rip-up raise the price until no two nets share a cell (PathFinder, McMurchie and Ebeling 1995)."""
        self.soft = {key: array("H", bytes(2 * self.n)) for key in self.g}
        self.hist = [array("f", bytes(4 * self.n)) for _ in range(NL)]
        self.pres = 0.5
        self.nc = True

    def add_soft(self, cells):
        for key, ks in cells.items():
            a = self.soft[key]
            for k in ks:
                a[k] += 1

    def sub_soft(self, cells):
        for key, ks in cells.items():
            a = self.soft[key]
            for k in ks:
                if a[k] > 0:
                    a[k] -= 1

    def add(self, cells):
        for key, ks in cells.items():
            a = self.g[key]
            for k in ks:
                a[k] += 1

    def sub(self, cells):
        for key, ks in cells.items():
            a = self.g[key]
            for k in ks:
                if a[k] > 0:
                    a[k] -= 1

    def keepout(self, x0, y0, x1, y1, layers, via=True):
        i0, j0 = self.cell(min(x0, x1), min(y0, y1))
        i1, j1 = self.cell(max(x0, x1), max(y0, y1))
        for j in range(max(0, j0), min(self.ny - 1, j1) + 1):
            for i in range(max(0, i0), min(self.nx - 1, i1) + 1):
                k = j * self.nx + i
                for L in layers:
                    self.keep[L][k] = 1
                if via:
                    self.novia[k] = 1

    # ---- the search -------------------------------------------------------
    def route(self, starts, goals, cls, layers=None, allow_via=True, max_pop=600000, bbox=None,
              via_cost=VIA_COST, layer_cost=None, own=0):
        """The search, and once more with the heuristic weighted GREEDY times if it ran out of budget: a long net on
        five routing layers, each with its own direction and layer costs, has a best path some 10 % dearer than the
        straight line the heuristic knows, and the exact search then opens every state inside that margin (2026-11-27:
        eleven nets of 60 to 90 mm, the ADC's data lines and the reference clock among them, ran through 600 000
        steps each with nothing in their way). The weighted search takes a path up to GREEDY times the best."""
        path = self._route(starts, goals, cls, layers, allow_via, max_pop, bbox, via_cost, layer_cost, own, self.weight)
        if path is None and self.last_why.startswith("search budget"):
            self.greedy_tries = getattr(self, "greedy_tries", 0) + 1
            path = self._route(starts, goals, cls, layers, allow_via, max_pop, bbox, via_cost, layer_cost, own, GREEDY)
            if path is not None:
                self.greedy_found = getattr(self, "greedy_found", 0) + 1
        return path

    def _route(self, starts, goals, cls, layers, allow_via, max_pop, bbox, via_cost, layer_cost, own, hw):
        """starts, goals: sets of (L, k).  Returns [(L, k), ...] or None.  own: the net's pour number (Grid.zone).
        layer_cost: {L: multiplier} on a layer's step costs (default 1).  A search that
        fails leaves the cells it explored in last_region (for the rip-up) and why in
        last_why."""
        nx, n = self.nx, self.n
        if bbox is None:
            i0, j0, i1, j1 = 0, 0, nx - 1, self.ny - 1
        else:
            i0, j0, i1, j1 = bbox
        grid = [self.g[(L, cls)] for L in range(NL)]
        vg = [self.g[(L, "via")] for L in range(NL)]
        nc = getattr(self, "nc", False)
        if nc:
            sgrid = [self.soft[(L, cls)] for L in range(NL)]
            svg = [self.soft[(L, "via")] for L in range(NL)]
            hist, pres = self.hist, self.pres
        vgs = tuple(vg)                               # a via needs its cell free on every routing layer
        guide = getattr(self, "guide", None)          # cells along the pair's other leg: steps elsewhere cost more
        keep = self.keep
        near = self.near
        zone = self.zone
        novia = self.novia
        use = list(layers) if layers is not None else list(range(NL))
        # a search's states are L * n + k in flat arrays kept between searches: a state's
        # cost is valid only where its stamp is this search's number, so nothing is cleared
        if getattr(self, "_best", None) is None:
            self._best = array("d", bytes(8 * NL * n))
            self._stamp = array("i", bytes(4 * NL * n))
            self._par = array("i", bytes(4 * NL * n))
            self._gen = 0
        self._gen += 1
        gen, best, stamp, par = self._gen, self._best, self._stamp, self._par
        goal = {L * n + k for (L, k) in goals}
        # the heuristic: the octile distance to the nearest of at most 24 representatives
        # of the goal (one a millimetre square), less what a representative may lie beyond
        # the goal's nearest cell, so it never overestimates by much
        reps = {}
        for (_, k) in goals:
            i, j = k % nx, k // nx
            reps.setdefault((i // 10, j // 10), (i, j))
        gpts = list(reps.values())
        if len(gpts) > 24:
            gpts = gpts[::max(1, len(gpts) // 24)]
        slack = 14 if len(reps) > 1 or len(goals) > 1 else 0

        def h(i, j):
            m = 1e18
            for gi, gj in gpts:
                a, b = abs(gi - i), abs(gj - j)
                v = (a + 0.414 * b) if a > b else (b + 0.414 * a)
                if v < m:
                    m = v
            m -= slack
            return m * 0.98 * hw if m > 0 else 0.0

        pq = []
        push, pop = heapq.heappush, heapq.heappop
        for (L, k) in starts:
            st = L * n + k
            if st in goal:
                return [(L, k)]
            if L not in use:
                continue
            best[st], stamp[st], par[st] = 0.0, gen, -1
            push(pq, (h(k % nx, k // nx), 0.0, st, -1))
        NB = [(1, 0, 1.0, 0), (-1, 0, 1.0, 0), (0, 1, 1.0, 1), (0, -1, 1.0, 1),
              (1, 1, 1.414, 2), (1, -1, 1.414, 3), (-1, 1, 1.414, 3), (-1, -1, 1.414, 2)]
        NB = [(di, dj, c, nd, dj * nx + di) for di, dj, c, nd in NB]
        cost = {}
        for L in range(NL):
            ph, pv = DIR_PENALTY[L]
            lc = layer_cost.get(L, 1.0) if layer_cost else 1.0
            cost[L] = (ph * lc, pv * lc, (ph + pv) * lc / 2.0)
        pops, found = 0, -1
        land, apart = LAND_CHECK, VIA_APART
        seen = self.last_region = []          # where a search that walls in went (rip-up)
        self.last_why = "?"
        while pq:
            f, gc, st, d = pop(pq)
            if best[st] < gc - 1e-9:
                continue
            pops += 1
            if pops < REGION:
                seen.append(st)
            if pops > max_pop:
                self.last_why = "search budget (%d steps)" % max_pop
                break
            if st in goal:
                found = st
                break
            L = st // n
            k = st - L * n
            i, j = k % nx, k // nx
            ph, pv, pd = cost[L]
            gl, kl, zl, al = grid[L], keep[L], zone[L], near[L]
            base = L * n
            for di, dj, c, nd, dk in NB:
                ii, jj = i + di, j + dj
                if ii < i0 or jj < j0 or ii > i1 or jj > j1:
                    continue
                kk = k + dk
                s2 = base + kk
                if kl[kk] or ((gl[kk] or (zl[kk] and zl[kk] != own)) and s2 not in goal):
                    continue                          # a keep-out never serves, not even as the goal's own cell
                if di and dj:
                    if gl[k + di] or gl[k + dj * nx] or kl[k + di] or kl[k + dj * nx]:
                        continue                      # a diagonal clips both corner cells (a rule area too)
                    cc = c * pd
                else:
                    cc = ph if di else pv
                if d >= 0 and d != nd:
                    cc += TURN_COST
                if al[kk]:
                    cc *= NEAR
                if guide is not None and not guide[kk]:
                    cc *= GUIDE_OUT
                if nc:
                    cc = cc * (1.0 + pres * sgrid[L][kk]) + hist[L][kk]
                ng = gc + cc
                if stamp[s2] != gen or ng < best[s2]:
                    best[s2], stamp[s2], par[s2] = ng, gen, st
                    push(pq, (ng + h(ii, jj), ng, s2, nd))
            via_ok = allow_via and not novia[k]
            if via_ok:
                for v in vgs:
                    if v[k]:
                        via_ok = False
                        break
            if via_ok:
                # not a second via within VIA_APART steps of the path's last: one path had changed layer twice 0.2 mm
                # apart (In4 to the back, two cells along, the back to the top), two drills of one net overlapping
                # (2026-11-27, 3V8_SW at (34.5, 11.3) and (34.7, 11.3) on build/trialX5: KiCad's hole_to_hole)
                cur = st
                for _ in range(apart):
                    pp = par[cur]
                    if pp < 0:
                        break
                    if pp // n != cur // n:
                        via_ok = False
                        break
                    cur = pp
            if via_ok:
                hv = None
                vc = via_cost
                if nc:
                    sv = 0
                    hs = 0.0
                    for LL in range(NL):
                        sv += svg[LL][k]
                        hs += hist[LL][k]
                    vc = via_cost * (1.0 + pres * sv) + hs
                for LL in use:
                    if LL == L:
                        continue
                    s2 = LL * n + k
                    # the cell the track lands on, on the layer it changes to, must take the track too: a via's own
                    # clearance is 0.24 mm from its centre, a 0.8 mm bus's 0.4, and a bus that came down a via 0.6 mm
                    # from a rail's track began there 0.05 mm from it (2026-11-27: four clearance errors on
                    # build/trialX5, each the end of a 0.8 mm track at a via); and never into a keep-out
                    if land and (keep[LL][k] or ((grid[LL][k] or (zone[LL][k] and zone[LL][k] != own)) and s2 not in goal)):
                        continue
                    ng = gc + vc
                    if stamp[s2] != gen or ng < best[s2]:
                        best[s2], stamp[s2], par[s2] = ng, gen, st
                        if hv is None:
                            hv = h(i, j)
                        push(pq, (ng + hv, ng, s2, -1))
        if found < 0:
            if pops <= max_pop:
                self.last_why = "walled in (%d steps)" % pops
            if pops >= REGION:
                self.last_region = []
            return None
        path, cur = [], found
        while cur >= 0:
            path.append((cur // n, cur % n))
            cur = par[cur]
        path.reverse()
        return path


def simplify(path, nx, x0=0.0, y0=0.0):
    """Runs of one direction on one layer become segments; a change of layer
    is a via.  Returns (segments [(L, x0, y0, x1, y1)], vias [(x, y)]); (x0, y0): the grid's origin (Grid.x0, y0)."""
    segs, vias = [], []
    if not path:
        return segs, vias
    pts = [(L, x0 + (k % nx) * PITCH, y0 + (k // nx) * PITCH) for L, k in path]
    i = 0
    while i < len(pts) - 1:
        L, x, y = pts[i]
        if pts[i + 1][0] != L:
            vias.append((x, y))
            i += 1
            continue
        dx, dy = round((pts[i + 1][1] - x) / PITCH), round((pts[i + 1][2] - y) / PITCH)
        j = i + 1
        while j + 1 < len(pts) and pts[j + 1][0] == L and \
                (round((pts[j + 1][1] - pts[j][1]) / PITCH), round((pts[j + 1][2] - pts[j][2]) / PITCH)) == (dx, dy):
            j += 1
        segs.append((L, x, y, pts[j][1], pts[j][2]))
        i = j
    return segs, vias


def covers(shape, x, y, m):
    """Does the shape's copper hold the whole disc of radius m at (x, y)?  A track of half width m ending there then
    adds no copper.  shape: as shape_cells takes; anything else (a pour, whose fill backs off from other nets) never."""
    kind = shape[0] if shape else None
    if kind == "disc":
        _, cx, cy, rad = shape
        return math.hypot(x - cx, y - cy) + m <= rad + 1e-6
    if kind == "seg":
        _, x0, y0, x1, y1, hw = shape
        ax, ay = x1 - x0, y1 - y0
        n = ax * ax + ay * ay
        t = 0.0 if n == 0 else max(0.0, min(1.0, ((x - x0) * ax + (y - y0) * ay) / n))
        return math.hypot(x - x0 - t * ax, y - y0 - t * ay) + m <= hw + 1e-6
    if kind == "rect":
        _, cx, cy, hw, hh, ang = shape
        ca, sa = math.cos(math.radians(ang)), math.sin(math.radians(ang))
        dx, dy = x - cx, y - cy
        ux, uy = dx * ca + dy * sa, -dx * sa + dy * ca
        return abs(ux) + m <= hw + 1e-6 and abs(uy) + m <= hh + 1e-6
    return False


def fit(grid, L, cells, shape, cls, tiny=False):
    """Of an item's cells on layer L, those a track of class `cls` may start or end on: clear of every other net's
    clearance for that class (the item's own net lifted out of the grid), or inside the item's own copper by the
    class's half width (covers).  The search enters any goal cell it is handed (route), so this is the only check
    there is on a track's last cell.  `tiny`: a pad too small for any cell to qualify keeps its cells."""
    g = grid.g[(L, cls)]
    hw = CLASSES[cls]
    out = []
    for k in cells:
        if not g[k] or tiny:
            out.append(k)
        elif shape is not None:
            x, y = grid.pos(k)
            if covers(shape, x, y, hw):
                out.append(k)
    return out


def _selftest():
    """The 2026-11-24 case: HEAT4_SET's 0.2 mm line ended on the end cell of its own 0.15 mm stub, 0.12 mm from
    SWDIO's via (the rules ask 0.15 mm).  A via of another net, a 0.15 mm stub of ours ending 0.3 mm east of it and
    0.35 mm below, and a 0.2 mm line routed to the stub from below.  Prints the clearance with every cell of the stub
    a goal (as before) and with fit's cells, and fails if fit's line comes nearer than 0.15 mm."""
    g = Grid(10.0, 10.0, edge_clear=0.0)
    via = ("disc", 5.22, 5.25, 0.225)
    g.add(g.obstacle(via, [0]))
    stub = ("seg", 6.29, 5.6, 5.53, 5.6, 0.075)
    cells = set(g.shape_cells(stub, 0.0))
    starts = {(0, g.k(5.5, 6.6))}

    def clearance(goal_cells):
        path = g.route(starts, {(0, k) for k in goal_cells}, "mid", layers=(0,), allow_via=False)
        segs, _ = simplify(path, g.nx)
        ex, ey = g.pos(path[-1][1])
        d = 1e9
        for _, x0, y0, x1, y1 in segs + [(0, ex, ey, ex, ey)]:
            ax, ay = x1 - x0, y1 - y0
            n = ax * ax + ay * ay
            t = 0.0 if n == 0 else max(0.0, min(1.0, ((5.22 - x0) * ax + (5.25 - y0) * ay) / n))
            d = min(d, math.hypot(5.22 - x0 - t * ax, 5.25 - y0 - t * ay) - 0.225 - CLASSES["mid"])
        return d

    old = clearance(cells)
    new = clearance(fit(g, 0, cells, stub, "mid"))
    print("router selftest: a 0.2 mm line to a 0.15 mm stub beside another net's via: %.3f mm with every stub cell a "
          "goal, %.3f mm with fit's (rules: %.3f)" % (old, new, RULE))
    if new < RULE - 1e-6:
        raise SystemExit("router selftest FAILED: a line ends %.3f mm from another net's via" % new)
    # The 2026-11-27 cases. A 0.8 mm line that starts on layer 1 and must end on layer 0, where another net's 0.3 mm
    # track stands 0.6 mm from the start. With layer 1 closed all round the start, the only move is a via there, and
    # the line's first cell on layer 0 would be 0.6 mm from the track's centre where 0.4 + 0.15 + CLEAR is asked: no
    # path. With layer 1 open, a path, its copper on layer 0 clear of the track, no two vias within VIA_APART steps.
    global LAND_CHECK
    was_land = LAND_CHECK
    LAND_CHECK = True
    for closed in (True, False):
        g = Grid(10.0, 10.0, edge_clear=0.0)
        g.add(g.obstacle(("seg", 5.0, 2.0, 5.0, 8.0, 0.15), [0]))
        if closed:
            for (x0, y0, x1, y1) in ((5.65, 4.0, 7.0, 6.0), (4.0, 4.0, 5.55, 6.0), (5.55, 4.0, 5.65, 4.95), (5.55, 5.05, 5.65, 6.0)):
                g.keepout(x0, y0, x1, y1, [1], via=False)
        else:
            g.keepout(6.05, 4.05, 7.05, 5.95, [1], via=False)
        path = g.route({(1, g.k(5.6, 5.0))}, {(0, g.k(8.5, 5.0))}, "fat", layers=(0, 1))
        need = CLASSES["fat"] + 0.15 + CLEAR
        if closed:
            if path is not None:
                raise SystemExit("router selftest FAILED: a 0.8 mm line came down a via 0.6 mm from another net's track")
            continue
        if path is None:
            raise SystemExit("router selftest FAILED: no path for the 0.8 mm line across two layers")
        near = min(abs(g.pos(k)[0] - 5.0) for L, k in path if L == 0)
        idx = [i for i, ((L, _), (L2, _2)) in enumerate(zip(path, path[1:])) if L != L2]
        print("router selftest: a 0.8 mm line down a via beside a 0.3 mm track: refused where it would land 0.60 mm "
              "from the track's centre; otherwise lands %.2f mm from it (rules: %.3f), %d via%s" % (
                  near, need, len(idx), "" if len(idx) == 1 else "s"))
        if near < need - 1e-6:
            raise SystemExit("router selftest FAILED: a 0.8 mm line lands %.2f mm from another net's track" % near)
        if any(b - a < VIA_APART for a, b in zip(idx, idx[1:])):
            raise SystemExit("router selftest FAILED: two vias of one path within %d steps" % VIA_APART)
    LAND_CHECK = was_land
    return old, new


if __name__ == "__main__":
    import sys
    if "--selftest" in sys.argv:
        _selftest()
