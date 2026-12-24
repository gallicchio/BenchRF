#!/usr/bin/env python3
"""The circuit as a model: parts whose pins know what they are, nets, and the rules that check them.

docs/METHOD.md sections 2.1 and 2.2. The blocks of the board (gen/blocks.py) add parts and connect their pins by
name; nothing here draws. From a Circuit come the checks, the KiCad netlist, the bill of materials and the budget.
Standard library only (and numpy for one small linear solve), so KiCad's own Python can import the tables.

A part type says, for each pin: its number, its name, its kind, and which of the part's supply pins powers it.
For each supply pin: the range it needs and its absolute maximum, with the data sheet's line. For its logic pins:
the levels they accept and make, as functions of their supply. A part type marked `provisional` was written from
memory and has not yet been transcribed from its data sheet (METHOD.md 2.3): the build lists every one.
"""
import collections
import json
import re

# pin kinds
PWR, GND, IN, OUT, IO, OD, PAS, ANA, NC = "pwr", "gnd", "in", "out", "io", "od", "pas", "ana", "nc"
LVDS_OUT, LVDS_IN = "lvds_out", "lvds_in"
DRIVERS = (OUT, IO)            # push-pull; OD is open drain and may share a net
RECEIVERS = (IN, IO)


class Level:
    """A logic threshold or output level as a function of its supply: a fraction of it, an offset from it, or a
    fixed voltage. Level(frac=0.7), Level(below=0.4) (supply minus 0.4 V), Level(v=0.4)."""

    def __init__(self, frac=None, below=None, v=None):
        self.frac, self.below, self.v = frac, below, v

    def at(self, vsup):
        if self.frac is not None:
            return self.frac * vsup
        if self.below is not None:
            return vsup - self.below
        return self.v


CMOS_IN = dict(vih=Level(frac=0.7), vil=Level(frac=0.3))
CMOS_OUT = dict(voh=Level(below=0.45), vol=Level(v=0.45))


class Pin:
    def __init__(self, num, name, kind, domain=None, **spec):
        self.num, self.name, self.kind, self.domain = str(num), name, kind, domain
        self.spec = spec            # vih, vil, voh, vol (Level); above_rail (V a pin may exceed its supply);
        #                             abs_v (absolute maximum whatever the supply); hiz (floats until configured)


class PartType:
    def __init__(self, value, pins, *, mpn="", lcsc="", footprint="", supplies=None, current=None, cite="",
                 provisional=True, desc="", prefix="U"):
        self.value, self.mpn, self.lcsc, self.footprint = value, mpn, lcsc, footprint
        self.pins = [p if isinstance(p, Pin) else Pin(*p) for p in pins]
        self.supplies = supplies or {}      # supply pin name -> dict(vmin, vmax, absmax, cite)
        self.current = current or {}        # supply pin name -> typical mA
        self.cite, self.provisional, self.desc, self.prefix = cite, provisional, desc, prefix
        self.by_name = collections.OrderedDict()
        for p in self.pins:
            self.by_name.setdefault(p.name, []).append(p)
        nums = [p.num for p in self.pins]
        dup = [n for n, k in collections.Counter(nums).items() if k > 1]
        if dup:
            raise ValueError("%s: pin numbers used twice: %s" % (value, dup))


def two_pin(kind, value, package="0402", lcsc="", prefix=None):
    return PartType(value, [Pin(1, "1", PAS), Pin(2, "2", PAS)], lcsc=lcsc, footprint=package, provisional=False,
                    prefix=prefix or kind, desc=kind)


class Inst:
    def __init__(self, ref, ptype, block, dnp, value=None):
        self.ref, self.type, self.block, self.dnp = ref, ptype, block, dnp
        self.value = value or ptype.value
        self.net = {}               # pin number -> net name, or None for a pin left open on purpose


class Rail:
    def __init__(self, name, nom, lo, hi, source, note="", parent=None):
        self.name, self.nom, self.lo, self.hi, self.source, self.note = name, nom, lo, hi, source, note
        self.parent = parent        # the rail its regulator runs from: off when that is off
        self.needs = ()             # rails its regulator's enable follows: off when any of them is off (gate())


class Circuit:
    def __init__(self, name):
        self.name = name
        self.parts = collections.OrderedDict()
        self.nets = collections.OrderedDict()           # net -> [(ref, pin number)]
        self.rails = collections.OrderedDict()
        self.derived = {}                               # a filtered node -> (parent rail, max drop in V)
        self.regs = collections.OrderedDict()           # a rail -> the regulator that makes it (see regulator())
        self.also_made = set()                          # (ref, pin name): second sources of a rail
        self.expected = {}                              # net -> the block that will take it, not yet in the model
        self.pairs = []                                 # (name, P net, N net)
        self.swapped = {}                               # ref -> (the pin the signal is on, the signal's net): a chip
                                                        # wired with its outputs AND its inputs exchanged on purpose
        self.rest_low = []                              # (net, why)
        self.tristate = {}                              # (ref, pin name) -> the select net that enables that output
        self.block = "top"
        self.findings = []

    # ---- building ----
    def rail(self, name, nom, tol=0.05, source="", lo=None, hi=None, note="", parent=None):
        a, b = nom * (1 - tol) if lo is None else lo, nom * (1 + tol) if hi is None else hi
        self.rails[name] = Rail(name, nom, min(a, b), max(a, b), source, note, parent)   # a negative rail too
        self.nets.setdefault(name, [])

    def gate(self, rail, *needs):
        """The regulator making `rail` is enabled from the rails `needs` (a divider from VADJ, say): in a state where
        any of them is off, so is `rail`."""
        self.rails[rail].needs = tuple(needs)

    def regulator(self, ref, out_pin, rail, nom, tol, parent, kind="ldo", dropout=0.0, imax=None, eff=0.88, note=""):
        """The rail `rail` is made by part `ref` at its pin named `out_pin`, from the rail `parent`.
        kind "ldo": what the rail delivers is drawn from the parent, and the parent must stay `dropout` volts above
        it. kind "buck": the parent supplies the rail's power divided by the efficiency `eff`. kind "switch": the
        rail is the parent less `dropout`, and `nom` and `tol` are ignored. kind "inverter": a negative rail from an
        inverting charge pump; the parent supplies its current and a tenth more."""
        if kind == "switch":
            p = self.rails[parent]
            self.rails[rail] = Rail(rail, p.nom, p.lo - dropout, p.hi, "%s, from %s" % (ref, parent), note, parent)
            self.nets.setdefault(rail, [])
        else:
            self.rail(rail, nom, tol, source="%s, from %s" % (ref, parent), note=note, parent=parent)
        self.regs[rail] = dict(ref=ref, pin=out_pin, parent=parent, kind=kind, dropout=dropout, imax=imax, eff=eff)

    def second_source(self, ref, out_pin):
        """Another part whose pin `out_pin` also feeds a rail that a regulator() already makes (two supplies joined
        on one bus): its output pin is not a load on that rail."""
        self.also_made.add((ref, out_pin))

    def expect(self, net, taker):
        """`net` leaves this block for one that is not in the model yet: its one pin is reported as waiting, not
        as an error. The line is deleted when the taker's block arrives (a net that is then still alone is an
        error again)."""
        self.expected[net] = taker

    def filtered(self, node, parent, drop=0.05, least=0.0):
        """A supply node behind a ferrite, a small resistor or a diode: `parent` less at most `drop` and at least `least` volts."""
        self.derived[node] = (parent, drop)
        self.least = getattr(self, "least", {})
        self.least[node] = least

    def add(self, ref, ptype, dnp=False, value=None, **conn):
        if ref in self.parts:
            raise ValueError("reference %s used twice" % ref)
        inst = Inst(ref, ptype, self.block, dnp, value)
        for name, net in conn.items():
            name = name.rstrip("_")                     # IN_ for a pin called IN
            if name not in ptype.by_name:
                raise ValueError("%s (%s) has no pin called %s" % (ref, ptype.value, name))
            for p in ptype.by_name[name]:
                self._tie(inst, p, net)
        for p in ptype.pins:
            if p.num not in inst.net:
                if p.kind == NC:
                    inst.net[p.num] = None
                else:
                    raise ValueError("%s (%s): pin %s %s is not connected and not marked open"
                                     % (ref, ptype.value, p.num, p.name))
        self.parts[ref] = inst
        return inst

    def tie(self, ref, nums, net):
        """Connect pins by number (pins that share a name, as a part's many "NC" pins, when only some of them go to
        the net)."""
        inst = self.parts[ref]
        for p in inst.type.pins:
            if p.num in nums:
                self._tie(inst, p, net)

    def _tie(self, inst, pin, net):
        inst.net[pin.num] = net
        if net is not None:
            self.nets.setdefault(net, []).append((inst.ref, pin.num))

    def two(self, ref, ptype, a, b, dnp=False):
        return self.add(ref, ptype, dnp=dnp, **{"1": a, "2": b})

    def pair(self, name, p_net, n_net):
        self.pairs.append((name, p_net, n_net))

    def swap(self, ref, pin_name, signal):
        """A comparator (or any chip with a differential input and output) wired with OUT+ on a pair's N leg and
        OUT- on its P leg, and its inputs exchanged to make up for it: `signal` is on its inverting input
        `pin_name`. The pair rule then asks for exactly that, both halves."""
        self.swapped[ref] = (pin_name, signal)

    def tristate_out(self, ref, pin_name, select):
        """Part `ref`'s output `pin_name` drives only while `select` is active and is released otherwise (a serial
        bus's data-out line). Several such outputs may share a net if no two of them have the same select."""
        self.tristate[(ref, pin_name)] = select

    def must_rest_low(self, net, why):
        self.rest_low.append((net, why))

    # ---- looking things up ----
    def pin(self, ref, num):
        return next(p for p in self.parts[ref].type.pins if p.num == num)

    def rail_range(self, net, state):
        """(lo, hi) of a supply net in a state of the board, None if it is not a supply, (0, 0) if it is off."""
        drop = least = 0.0
        while net in self.derived:
            least += self.least[net]
            net, d = self.derived[net]
            drop += d
        if net == "GND":
            return (0.0, 0.0)
        if net not in self.rails:
            return None
        up = net
        while up is not None:                           # a rail is off when it, or what feeds it, is off
            if up in state.get("on", ()):               # ... unless the state feeds it another way (the jack)
                break
            if up in state.get("off", ()):
                return (0.0, 0.0)
            if up in self.rails and any((self.rail_range(n, state) or (0, 1))[1] == 0 for n in self.rails[up].needs):
                return (0.0, 0.0)
            up = self.rails[up].parent if up in self.rails else None
        r = self.rails[net]
        lo, hi = state.get("set", {}).get(net, (r.lo, r.hi))
        return (lo - drop, hi - least)

    def supply_of(self, inst, pin, state):
        """The range of the supply that powers a logic pin."""
        if not pin.domain:
            return None
        sp = inst.type.by_name[pin.domain][0]
        return self.rail_range(inst.net.get(sp.num), state)

    # ---- the rules ----
    def say(self, level, rule, text):
        self.findings.append((level, rule, text))

    def check(self, states):
        self.findings = []
        self._connected()
        for st in states:
            self._supplies(st)
            self._headroom(st)
            self._dividers(st)
            self._levels(st)
            self._backpower(st)
        self._conflicts()
        self._pairs()
        for st in states:
            self._rest_low(st)
        for inst in self.parts.values():
            if inst.type.provisional:
                self.say("note", "transcribe", "%s (%s) is provisional: not yet transcribed from its data sheet"
                         % (inst.ref, inst.type.value))
        return self.findings

    def _fitted(self, ref):
        return not self.parts[ref].dnp

    def _connected(self):
        for net, nodes in self.nets.items():
            live = [n for n in nodes if self._fitted(n[0])]
            if net in self.rails or net == "GND" or net in self.derived:
                continue
            if len(live) == 1:
                if net in self.expected:
                    self.say("waiting", "one-pin net", "%s reaches only %s pin %s; to come: %s"
                             % (net, live[0][0], live[0][1], self.expected[net]))
                else:
                    self.say("error", "one-pin net", "%s reaches only %s pin %s" % (net, live[0][0], live[0][1]))
            elif len(live) > 1 and net in self.expected and len({r for r, n in live}) > 1 and \
                    not all(len(self.parts[r].type.pins) == 2 for r, n in live[1:]):
                pass                                     # taken by now: build_model lists stale expectations

    def _headroom(self, st):
        """Every regulator's input stays far enough above (for a negative rail: is enough for) what it makes."""
        for rail, g in self.regs.items():
            if g["kind"] not in ("ldo", "buck"):
                continue
            pr = self.rail_range(g["parent"], st)
            if pr is None or pr[1] == 0:
                continue
            need = self.rails[rail].hi + g["dropout"]
            if pr[0] < need - 1e-9:
                self.say("error", "headroom", "[%s] %s makes %s (up to %.2f V) and needs %.2f V in; %s can be as low as "
                         "%.2f V" % (st["name"], g["ref"], rail, self.rails[rail].hi, need, g["parent"], pr[0]))

    def _dividers(self, st):
        """A pin held only by resistors to supplies (an enable on a divider, a pull-up): the voltage the resistors
        put on it, with every supply at its highest, against the pin's maximum. A level nobody drives is a level
        somebody must compute."""
        for net, nodes in self.nets.items():
            if net in self.rails or net == "GND" or net in self.derived:
                continue
            pins = [(self.parts[r], self.pin(r, n)) for r, n in nodes if not self.parts[r].dnp]
            if any(p.kind in (OUT, IO, OD, LVDS_OUT, PWR) for i, p in pins if len(i.type.pins) > 2):
                continue                                 # something drives it: _levels looks at that
            g = gv = 0.0
            for inst, p in pins:
                if len(inst.type.pins) != 2 or inst.type.prefix != "R":
                    continue
                other = [v for k, v in inst.net.items() if k != p.num][0]
                rng = self.rail_range(other, st) if other else None
                ohm = ohms(inst.value)
                if rng is None or not ohm:
                    g = None                             # a resistor to another signal: not a plain divider
                    break
                g += 1.0 / ohm
                gv += max(rng[1], 0.0) / ohm
            if not g:
                continue
            v = gv / g
            for inst, p in pins:
                if len(inst.type.pins) <= 2:
                    continue
                sup = self.supply_of(inst, p, st)
                limit = min(p.spec.get("abs_v", 1e9), (sup[1] if sup else 1e9) + p.spec.get("above_rail", 1e9))
                if v > limit + 1e-9:
                    # over the rail by a diode's worth, through the resistors' own resistance: what flows into the
                    # pin's clamp, if its definition rates one (as _levels allows a series resistor)
                    if p.spec.get("abs_v", 1e9) > limit and (v - limit) * g * 1000 <= p.spec.get("clamp_ma", 0):
                        continue
                    self.say("error", "over a pin's maximum", "[%s] %s pin %s %s sits at %.2f V on its resistors (%s), "
                             "and is limited to %.2f V" % (st["name"], inst.ref, p.num, p.name, v, net, limit))

    def _supplies(self, st):
        made = {(g["ref"], g["pin"]) for g in self.regs.values()} | self.also_made
        for inst in self.parts.values():
            if inst.dnp:
                continue
            for sname, s in inst.type.supplies.items():
                if (inst.ref, sname) in made:
                    continue                             # a regulator's output: the rail is this pin's doing
                for p in inst.type.by_name[sname]:
                    net = inst.net.get(p.num)
                    rng = self.rail_range(net, st)
                    if rng is None:
                        self.say("error", "supply", "%s pin %s %s is on %s, which is not a supply"
                                 % (inst.ref, p.num, p.name, net))
                        continue
                    lo, hi = rng
                    if s.get("ref") and s["ref"] in inst.type.by_name:   # a range across two supply pins (V+ to V-), not to ground
                        rp = inst.type.by_name[s["ref"]][0]
                        rr = self.rail_range(inst.net.get(rp.num), st)
                        if rr is None:
                            self.say("error", "supply", "%s pin %s %s is on %s, which is not a supply"
                                     % (inst.ref, rp.num, rp.name, inst.net.get(rp.num)))
                            continue
                        if hi == 0 or rr == (0.0, 0.0) and rp.name != "GND" and inst.net.get(rp.num) != "GND":
                            continue                     # one of the two is off: looked at by _levels
                        lo, hi = lo - rr[1], hi - rr[0]
                    if hi > s.get("absmax", 1e9):
                        self.say("error", "absolute maximum", "[%s] %s %s: %s can reach %.2f V, over the %.2f V maximum"
                                 % (st["name"], inst.ref, p.name, net, hi, s["absmax"]))
                    if hi == 0:
                        continue                         # this supply is off in this state: looked at by _levels
                    vmin = -1e9 if s["vmin"] is None else s["vmin"]
                    vmax = 1e9 if s["vmax"] is None else s["vmax"]
                    if lo < vmin - 1e-9 or hi > vmax + 1e-9:
                        self.say("error", "supply", "[%s] %s %s wants %.2f to %.2f V and %s gives %.2f to %.2f V"
                                 % (st["name"], inst.ref, p.name, vmin, vmax, net, lo, hi))

    def _group(self, net, seen=None):
        """The nets joined to `net` through fitted two-pin parts of 1 kohm or less (series resistors, ferrites):
        for logic levels they are one signal. Returns {net: ohms from the starting net}."""
        out, todo = {net: 0.0}, [net]
        while todo:
            n = todo.pop()
            for ref, num in self.nets.get(n, []):
                inst = self.parts[ref]
                if inst.dnp or len(inst.type.pins) != 2 or inst.type.prefix not in ("R", "FB"):
                    continue
                ohm = ohms(inst.value)
                if ohm is None or ohm > 1000:
                    continue
                other = [v for k, v in inst.net.items() if k != num][0]
                if other is None or other in self.rails or other == "GND" or other in self.derived or other in out:
                    continue
                out[other] = out[n] + ohm
                todo.append(other)
        return out

    def _levels(self, st):
        done = set()
        for net in self.nets:
            if net in done or net in self.rails or net == "GND" or net in self.derived:
                continue
            group = self._group(net)
            done.update(group)
            drv, rcv = [], []
            for g, r_series in group.items():
                for ref, num in self.nets[g]:
                    inst = self.parts[ref]
                    if inst.dnp:
                        continue
                    p = self.pin(ref, num)
                    if p.kind in DRIVERS and "voh" in p.spec:
                        drv.append((inst, p, r_series))
                    if p.kind in RECEIVERS and "vih" in p.spec:
                        rcv.append((inst, p, r_series))
            # A driver's tabulated levels are at its rated load current. Into inputs alone, or inputs and resistors
            # of 1 kohm or more, the level is its light-load one (the data sheet's 100 uA row), where it has one.
            heavy = False
            for g in group:
                for ref, num in self.nets[g]:
                    inst = self.parts[ref]
                    if not inst.dnp and len(inst.type.pins) == 2 and inst.type.prefix == "R":
                        other = [v for k, v in inst.net.items() if k != num][0]
                        if other is not None and (other == "GND" or other in self.rails or other in self.derived) \
                                and (ohms(inst.value) or 0) < 1000:
                            heavy = True
            quiet = not st.get("configured", True) and any(g in self._rest_low_nets() for g in group)
            for di, dp, dr in drv:
                ds = self.supply_of(di, dp, st)
                if ds is None or ds[1] == 0:
                    continue                             # an unpowered driver drives nothing
                if not st.get("configured", True) and (dp.spec.get("hiz") or quiet):
                    continue                             # floating until configured, or held low until then
                voh_s = dp.spec["voh"] if heavy else dp.spec.get("voh_light", dp.spec["voh"])
                vol_s = dp.spec["vol"] if heavy else dp.spec.get("vol_light", dp.spec["vol"])
                voh_min, voh_max, vol_max = voh_s.at(ds[0]), ds[1], vol_s.at(ds[0])
                dnet = di.net.get(di.type.by_name[dp.domain][0].num)
                for ri, rp, rr in rcv:
                    if ri is di and rp is dp:
                        continue
                    rs = self.supply_of(ri, rp, st)
                    if rs is None:
                        continue
                    who = "[%s] %s %s -> %s %s on %s" % (st["name"], di.ref, dp.name, ri.ref, rp.name, net)
                    limit = min(rp.spec.get("abs_v", 1e9), rs[1] + rp.spec.get("above_rail", 0.3))
                    if voh_max > limit + 1e-9 and rs[1] == 0 and net in st.get("held_low", ()):
                        note = ("note", "held low by firmware", "%s: this part is off in this state and only the firmware keeps "
                                "the line low (a series resistor limits a mistake)" % who)
                        if note not in self.findings:
                            self.findings.append(note)
                    elif voh_max > limit + 1e-9:
                        series = abs(dr - rr)
                        if series >= 100 and (voh_max - limit) / series <= rp.spec.get("clamp_ma", 0) / 1000.0:
                            pass                         # a series resistor holds the clamp current in its rating
                        else:
                            self.say("error", "over a pin's maximum", "%s: up to %.2f V into a pin limited to %.2f V%s"
                                     % (who, voh_max, limit, " (its supply is off)" if rs[1] == 0 else ""))
                    if rs[1] == 0:
                        continue
                    vih, vil = rp.spec["vih"].at(rs[1]), rp.spec["vil"].at(rs[0])
                    if ri.net.get(ri.type.by_name[rp.domain][0].num) == dnet:
                        # one rail feeds both: it is at one voltage, so compare at each end of its range, not across
                        worst = max((ds[0], ds[1]), key=lambda v: rp.spec["vih"].at(v) - voh_s.at(v))
                        voh_min, vih = voh_s.at(worst), rp.spec["vih"].at(worst)
                        worst = max((ds[0], ds[1]), key=lambda v: vol_s.at(v) - rp.spec["vil"].at(v))
                        vol_max, vil = vol_s.at(worst), rp.spec["vil"].at(worst)
                    else:
                        voh_min, vol_max = voh_s.at(ds[0]), vol_s.at(ds[0])
                    if voh_min < vih - 1e-9:
                        self.say("error", "logic high too low", "%s: high is at least %.2f V, the input wants %.2f V"
                                 % (who, voh_min, vih))
                    if vol_max > vil + 1e-9:
                        self.say("error", "logic low too high", "%s: low is at most %.2f V, the input wants %.2f V"
                                 % (who, vol_max, vil))

    # ---- an unpowered part's pins, driven from parts and rails that are on (CLAUDE_PCB.md: gate a part's supply and
    # you must also gate whatever drives its inputs). _levels judges logic drivers into logic inputs; this judges
    # every source: logic and LVDS outputs, analog outputs (an analog pin whose name says OUT), and rails reached
    # through resistors, into any signal pin of a part none of whose positive supplies is on.
    CLAMP_MA_DEFAULT = 10.0          # where a pin's definition gives no input current: the usual analog part's +/-10 mA
    # parts held off by a pin: (pin name, on when high). A part whose enable pin can only be low is not a source.
    ENABLE_PINS = {"THS4541": ("PD", True)}

    def _unpowered(self, inst, st):
        sup = [self.rail_range(inst.net.get(p.num), st) for p in inst.type.pins if p.kind == PWR]
        sup = [r for r in sup if r is not None and r[1] >= 0]
        return bool(sup) and all(r[1] == 0 for r in sup)

    def _part_off(self, inst, st):
        """Unpowered, or held off by its enable pin: it drives nothing."""
        if self._unpowered(inst, st):
            return True
        en = self.ENABLE_PINS.get(inst.type.value)
        if en:
            q = inst.type.by_name[en[0]][0]
            net = inst.net.get(q.num)
            high = net not in (None, "GND") and any(v > 0 for v, r, w in self._sources(net, st, skip=inst.ref))
            return high != en[1]
        return False

    def _pin_off(self, inst, p, st):
        """A pin is unpowered when its own supply is off (a logic pin), or its part's every supply is (an analog one)."""
        if p.domain:
            r = self.supply_of(inst, p, st)
            return r is not None and r[1] == 0
        return self._unpowered(inst, st)

    def _pin_volts(self, inst, p, st):
        """The most a source pin can put out: its own supply's top, or its part's highest supply."""
        if p.domain:
            r = self.supply_of(inst, p, st)
            return r[1] if r else 0.0
        if self._part_off(inst, st):
            return 0.0
        sp = [self.rail_range(inst.net.get(q.num), st) for q in inst.type.pins if q.kind == PWR]
        return max([r[1] for r in sp if r is not None] or [0.0])

    def _sources(self, net, st, skip=None):
        """What can push current into `net`: [(volts, series ohms, what)], walking through resistors, ferrites and
        inductors of any value (not capacitors)."""
        out, seen, todo = [], {net: 0.0}, [net]
        while todo:
            n = todo.pop()
            rr = self.rail_range(n, st) if (n in self.rails or n in self.derived) else None
            if rr is not None:
                if rr[1] > 0:
                    out.append((rr[1], seen[n], "the rail " + n))
                continue
            for ref, num in self.nets.get(n, []):
                inst = self.parts[ref]
                if inst.dnp or ref == skip:
                    continue
                p = self.pin(ref, num)
                if len(inst.type.pins) == 2 and inst.type.prefix in ("R", "FB", "L"):
                    ohm = ohms(inst.value) if inst.type.prefix == "R" else 0.0
                    other = [v for k, v in inst.net.items() if k != num][0]
                    if other is None or other == "GND" or ohm is None:
                        continue
                    if other not in seen or seen[other] > seen[n] + ohm:
                        seen[other] = seen[n] + ohm
                        todo.append(other)
                    continue
                src = p.kind in (OUT, IO, LVDS_OUT) or (p.kind == ANA and "OUT" in p.name.upper())
                if src and not st.get("configured", True) and (p.spec.get("hiz") or n in self._rest_low_nets()):
                    src = False                          # floating until configured, or held low until then
                if src:
                    v = self._pin_volts(inst, p, st)
                    if v > 0:
                        out.append((v, seen[n], "%s %s" % (ref, p.name)))
        return out

    def _rest_low_nets(self):
        return {n for n, why in self.rest_low}

    def _backpower(self, st):
        for inst in self.parts.values():
            if inst.dnp or len(inst.type.pins) <= 2:
                continue
            for p in inst.type.pins:
                if p.kind in (PWR, GND, NC, PAS) or not self._pin_off(inst, p, st):
                    continue
                net = inst.net.get(p.num)
                if net is None or net == "GND":
                    continue
                limit = min(p.spec.get("abs_v", 1e9), p.spec.get("above_rail", 0.3))
                clamp = p.spec.get("clamp_ma", self.CLAMP_MA_DEFAULT)
                for v, r, what in self._sources(net, st, skip=inst.ref):
                    if v <= limit + 1e-9:
                        continue
                    ma = (v - limit) / r * 1000 if r > 0 else float("inf")
                    if ma > clamp:
                        self.say("error", "into an unpowered part",
                                 "[%s] %s pushes up to %.2f V%s into %s %s on %s, whose supplies are off: %s "
                                 "where the pin allows %.0f mA%s"
                                 % (st["name"], what, v, (" through %.0f ohm" % r) if r else "", inst.ref, p.name, net,
                                    ("%.1f mA" % ma) if r else "no resistance", clamp,
                                    "" if "clamp_ma" in p.spec else " (assumed: its definition gives none)"))

    def _conflicts(self):
        for net, nodes in self.nets.items():
            if net in self.rails or net == "GND":
                continue
            d = [(r, n) for r, n in nodes if self._fitted(r) and self.pin(r, n).kind in (OUT, LVDS_OUT)]
            sel = [self.tristate.get((r, self.pin(r, n).name)) for r, n in d]
            if len(d) > 1 and all(sel) and len(set(sel)) == len(sel):
                continue                                 # released outputs, each with a select of its own
            if len(d) > 1:
                self.say("error", "two drivers", "%s is driven by %s" % (net, ", ".join("%s pin %s" % x for x in d)))

    def _pairs(self):
        for name, pn, nn in self.pairs:
            for net, want in ((pn, "P"), (nn, "N")):
                for ref, num in self.nets.get(net, []):
                    p = self.pin(ref, num)
                    if p.kind not in (LVDS_OUT, LVDS_IN):
                        continue
                    pol = polarity(p.name)
                    if ref in self.swapped:
                        # exchanged on purpose: the outputs must both be crossed, and the signal on the declared
                        # inverting input, or the pair's sense at the far end is not what the circuit says
                        pin_name, signal = self.swapped[ref]
                        on = [n for n, q in self.parts[ref].net.items() if self.pin(ref, n).name == pin_name]
                        if pol and pol == want:
                            self.say("error", "pair polarity", "%s: %s is declared swapped, but pin %s %s is on the "
                                     "%s leg (%s)" % (name, ref, num, p.name, want, net))
                        elif not on or self.parts[ref].net[on[0]] != signal:
                            self.say("error", "pair polarity", "%s: %s is declared swapped with %s on %s, which "
                                     "carries %s" % (name, ref, signal, pin_name,
                                                     self.parts[ref].net[on[0]] if on else "nothing"))
                        continue
                    if pol and pol != want:
                        self.say("error", "pair polarity", "%s: %s pin %s %s is on the %s leg (%s)"
                                 % (name, ref, num, p.name, want, net))
            if not self.nets.get(pn) or not self.nets.get(nn):
                self.say("error", "pair", "%s: a leg has no pins (%s, %s)" % (name, pn, nn))

    def _rest_low(self, st):
        """Each net that must rest low: with every pin that floats until configured (hiz) open, is there a DC path
        of resistors to ground, and does it win against any path to a supply that is up? One resistor deep."""
        for net, why in self.rest_low:
            g_gnd = g_up = 0.0
            v_up = 0.0
            for g in self._group(net):
                for ref, num in self.nets.get(g, []):
                    inst = self.parts[ref]
                    if inst.dnp or inst.type.prefix != "R":
                        continue
                    ohm = ohms(inst.value)
                    other = [v for k, v in inst.net.items() if k != num][0]
                    rng = self.rail_range(other, st) if other else None
                    if other == "GND" or (rng is not None and rng[1] == 0):
                        g_gnd += 1.0 / ohm
                    elif rng is not None:
                        g_up += 1.0 / ohm
                        v_up = max(v_up, rng[1])
            if g_gnd == 0:
                self.say("error", "rests low", "[%s] %s has no resistor to ground (%s)" % (st["name"], net, why))
                continue
            v = v_up * g_up / (g_up + g_gnd)
            if v > 0.3:
                self.say("error", "rests low", "[%s] %s rests at %.2f V, not low (%s)" % (st["name"], net, v, why))

    # ---- what comes out ----
    def budget(self, extra=None):
        """Typical mA on each supply net, from the part types' figures. `extra` adds loads the part types do not
        carry (a part whose current depends on how it is used): {net: [(what, mA)]}."""
        out = collections.OrderedDict()
        made = {(g["ref"], g["pin"]) for g in self.regs.values()} | self.also_made
        for inst in self.parts.values():
            if inst.dnp:
                continue
            for sname, ma in inst.type.current.items():
                if (inst.ref, sname) in made or not ma:
                    continue
                net = inst.net[inst.type.by_name[sname][0].num]
                while net in self.derived:               # behind a ferrite: the same rail's current
                    net = self.derived[net][0]
                out.setdefault(net, []).append((inst.ref, inst.type.value, ma))
        for net, rows in (extra or {}).items():
            for what, ma in rows:
                out.setdefault(net, []).append((what, "", ma))
        return out

    def tree(self, extra=None):
        """The power tree: for every rail, what its own parts draw, what the rails made from it draw from it, and
        the total, in mA; with an error for each regulator over its rated current. -> ordered {rail: dict}"""
        own = {net: sum(r[2] for r in rows) for net, rows in self.budget(extra).items()}
        kids = collections.defaultdict(list)
        for rail, g in self.regs.items():
            kids[g["parent"]].append(rail)
        out = collections.OrderedDict()

        def total(rail):
            if rail in out:
                return out[rail]["total"]
            passed = 0.0
            rows = []
            for k in kids.get(rail, []):
                g, t = self.regs[k], total(k)
                if g["kind"] == "buck":
                    i = t * self.rails[k].nom / (g["eff"] * self.rails[rail].nom)
                elif g["kind"] == "inverter":
                    i = 1.1 * t                          # a charge pump that inverts: what goes out comes in, and a little more
                else:
                    i = t
                rows.append((k, i))
                passed += i
            out[rail] = dict(own=own.get(rail, 0.0), feeds=rows, total=own.get(rail, 0.0) + passed)
            g = self.regs.get(rail)
            if g and g["imax"] and out[rail]["total"] > g["imax"]:
                self.say("error", "regulator current", "%s gives %s %.0f mA and is rated for %.0f mA"
                         % (g["ref"], rail, out[rail]["total"], g["imax"]))
            return out[rail]["total"]
        for rail in self.rails:
            total(rail)
        return out

    def netlist_kicad(self, path):
        """The netlist in KiCad's own format, for comparing with what KiCad exports from the drawn schematic."""
        L = ['(export (version "E")', "  (components"]
        for inst in self.parts.values():
            L.append('    (comp (ref "%s") (value "%s") (footprint "%s")%s)'
                     % (inst.ref, inst.value, inst.type.footprint, ' (property (name "dnp"))' if inst.dnp else ""))
        L.append("  )")
        L.append("  (nets")
        for i, (net, nodes) in enumerate(self.nets.items(), 1):
            if not nodes:
                continue
            L.append('    (net (code "%d") (name "%s")' % (i, net))
            for ref, num in nodes:
                L.append('      (node (ref "%s") (pin "%s"))' % (ref, num))
            L.append("    )")
        L += ["  )", ")"]
        open(path, "w").write("\n".join(L) + "\n")

    def dump(self, path):
        json.dump(dict(parts={r: dict(value=i.value, type=i.type.value, block=i.block, dnp=i.dnp, lcsc=i.type.lcsc,
                                      footprint=i.type.footprint, pins=i.net) for r, i in self.parts.items()},
                       nets=self.nets, rails={k: vars(v) for k, v in self.rails.items()}),
                  open(path, "w"), indent=1)


def ohms(value):
    """'10k' -> 10000.0, '100R' -> 100.0, '4k7' -> 4700.0, '0R' -> 0.0; None if it is not a resistance."""
    m = re.match(r"^(\d+(?:\.\d+)?)([RkM])(\d*)$", str(value).split()[0] if str(value).strip() else "")     # "100k 0.1%": its tolerance after it
    if not m:
        return None
    mult = {"R": 1.0, "k": 1e3, "M": 1e6}[m.group(2)]
    whole = float(m.group(1)) + (float("0." + m.group(3)) if m.group(3) else 0.0)
    return whole * mult


def polarity(pin_name):
    n = pin_name.upper()
    if re.search(r"(_P|\+)$", n):
        return "P"
    if re.search(r"(_N|-)$", n):
        return "N"
    return None
