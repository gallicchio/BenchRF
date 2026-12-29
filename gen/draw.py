#!/usr/bin/env python3
"""Draw the circuit as KiCad sheets, read them back through KiCad, and compare with the model.

    python3 gen/draw.py                      everything; exit 1 on any difference or ERC error
    python3 gen/draw.py --only ports_a ...   only these sheets, each plotted to build/sch_preview/<sheet>.png

The circuit is gen/circuit.py's; the schematic is a view of it. Each sheet is a short program (gen/sheet_*.py) written
with the toolbox of gen/sch.py: it places the model's parts by reference and draws the wires; values, footprints and nets
are looked up. Global labels join the sheets. KiCad then upgrades the files to its own format, runs its ERC and exports
its netlist, and that netlist is compared with the model's, pin by pin and name by name: a slip of the drawing is an
error here and never a fault of the circuit.

Writes hardware/BenchRF.kicad_sch (the root, gen/sch_root.py) and a file for each sheet, hardware/lib/BenchRF.kicad_sym,
hardware/sym-lib-table, hardware/fp-lib-table, hardware/checks/erc.json, hardware/checks/netlist.net and
docs/SCHEMATIC_CHECKS.md. The same circuit gives the same bytes on every run.
"""
import collections
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import kienv                                                            # noqa: E402
import board_info as BI                                                 # noqa: E402
import kisch                                                            # noqa: E402
import sexp                                                             # noqa: E402
import circuit                                                          # noqa: E402
import project                                                          # noqa: E402
import sch                                                              # noqa: E402
import sch_sym                                                          # noqa: E402,F401  (fills sch.ARR)
import sch_text_check                                                   # noqa: E402
from model import PWR                                                   # noqa: E402

import sch_root                                                         # noqa: E402
import sheet_chain                                                      # noqa: E402
import sheet_controller                                                 # noqa: E402
import sheet_leds                                                       # noqa: E402
import sheet_link                                                       # noqa: E402
import sheet_loose                                                      # noqa: E402
import sheet_ports                                                      # noqa: E402
import sheet_power                                                      # noqa: E402
import sheet_sense                                                      # noqa: E402
import sheet_source                                                     # noqa: E402
import sheet_trigger                                                    # noqa: E402
import sheet_trunk                                                      # noqa: E402

NAME, HW = BI.NAME, BI.HW
kisch.POWER_LIB = NAME
FIXED_DATE = BI.DATE + "T00:00:00"                      # in place of the time KiCad writes into its reports
CREDIT = "Jason Gallicchio with Claude"
# name -> what draws it: paper, title, one line for the root's box, the function
Sheet = collections.namedtuple("Sheet", "paper title says module draw")
SHEETS = collections.OrderedDict()
for _n, _t, _s, _d in (
        ("instrument_1", "instrument 1", "Jack I1, mode switch M1, trunk switch T1, extras switch X1; AUX1, E1A, E1B.", lambda c: sheet_trunk.one_instrument(c, 1)),
        ("instruments_2_3", "instruments 2 and 3", "Jacks I2 and I3, trunk switches T, extras switches X; E2A to E3B.",
         lambda c: sheet_trunk.two_instruments(c, (2, 3))),
        ("instrument_4", "instrument 4", "Jack I4, mode switch M4, trunk switch T4, extras switch X4; AUX2, E4A, E4B.", lambda c: sheet_trunk.one_instrument(c, 4))):
    SHEETS[_n] = Sheet(sheet_trunk.PAPER, _t + (": trunks, expansion" if "2" in _t else ": trunk, expansion, AUX"), _s, "sheet_trunk", _d)
for _p in ((1, 2), (3, 4), (5, 6), (7, 8)):
    SHEETS["ports_%d_%d" % _p] = Sheet(sheet_ports.PAPER, "board ports %d and %d: standards and jacks" % _p, sheet_ports.SAYS, "sheet_ports",
                                       lambda c, _p=_p: sheet_ports.draw(c, _p))
for _n, _m in (("link", sheet_link), ("source", sheet_source), ("controller", sheet_controller), ("chain", sheet_chain), ("sense", sheet_sense),
               ("power", sheet_power), ("leds", sheet_leds), ("trigger", sheet_trigger)):
    SHEETS[_n] = Sheet(_m.PAPER, _m.TITLE, _m.SAYS, _m.__name__, _m.draw)
LOOSE = Sheet(sheet_loose.PAPER, sheet_loose.TITLE, sheet_loose.SAYS, "sheet_loose", sheet_loose.draw)
# ERC warnings that may stand, and why. Any other warning is listed in the report as "not explained"
EXPLAINED = {}


def new_sheet(name, sh, root=True):
    """An empty page. With `root` its symbols carry the path they have under the root sheet."""
    fn = name + ".kicad_sch"
    return kisch.Sch(NAME, fn, paper=sh.paper, title="%s: %s" % (NAME, sh.title), rev=BI.REV, date=BI.DATE, company=CREDIT,
                     root=kisch.uuid_for(NAME, NAME + ".kicad_sch") if root else None,
                     sheet_box_uuid=kisch.uuid_for(NAME, "sheetbox", fn) if root else None,
                     comments=["Drawn by gen/%s.py from the circuit (gen/circuit.py): a view, not the source" % sh.module,
                               BI.LICENCE])


def draw_sheet(c, name, sh, root=True):
    """One sheet drawn and checked: (the page, its problems)."""
    problems = []
    for again in (False, True):
        s = new_sheet(name, sh, root)
        sch.begin(s, c, name)
        sh.draw(c)
        flip = sch.reversed_parts()
        if not flip:
            break
        if again:
            problems.append("%s: drawn turned round and still the other way: %s" % (name, " ".join(sorted(flip))))
            break
        sch.FLIP |= flip                                 # once more, with those parts' pin 1 at their pin-1 net
        for r in [r for r, on in sch.DRAWN.items() if on == name]:
            del sch.DRAWN[r]
    return s, problems + sch.done()


def draw_root(c, sheets):
    """The first page: (the page, its problems)."""
    root = kisch.Sch(NAME, NAME + ".kicad_sch", paper=sch_root.PAPER, title="%s: the block diagram" % NAME, rev=BI.REV, date=BI.DATE,
                     company=CREDIT, comments=["Drawn by gen/sch_root.py from the plan (gen/rfplan.py): a view, not the source", BI.LICENCE])
    return root, sch_root.draw(root, c, sheets, {b: k + 2 for k, b in enumerate(sheets)})


def prepare(c):
    """KiCad's own R, C, L and so on, a power symbol for every supply, and which nets ERC needs told are driven."""
    share = kienv.share()
    for k, lid in sch.STOCK_FROM.items():
        node = kisch.SYMS.stock(lid, os.path.join(share, "symbols"))
        kisch.SYMS._sym[sch.STOCK[k]] = (node, kisch._pins_of(node))
    sch.define_button()
    sch.RN_ROWS = switch_rows(c)
    sch.RF = set(project.RF_NETS)
    sch.flag_sym()
    for rail, g in c.regs.items():                       # a regulator's output pin drives its rail
        if g["ref"][0] not in "RD":                      # through a resistor or a diode KiCad sees no source: a mark says so
            sch.SOURCES.add((c.parts[g["ref"]].type.value, g["pin"]))
    for n in ["GND"] + list(c.rails) + sorted(sch.FLAG_AS_RAIL):
        kisch.make_power(kisch.power_lib_id(n), n, down=(n == "GND"))
    sourced = {inst.net.get(p.num) for inst in c.parts.values() for p in inst.type.pins if (inst.type.value, p.name) in sch.SOURCES}
    powered = {inst.net.get(p.num) for inst in c.parts.values() for p in inst.type.pins if p.kind == PWR}
    sch.NEED = ({"GND"} | set(c.rails) | sch.FLAG_AS_RAIL | powered) - sourced - {None}
    return share


def switch_rows(c):
    """The resistor array's pins in the order V1, V2, V3, V4 of the switch it holds: the layout chooses it, the same for
    every switch."""
    rows = set()
    for ref, inst in c.parts.items():
        if inst.type.prefix == "RN":
            rows.add(tuple(sorted("1234", key=lambda p: inst.net[p][-1])))
    if len(rows) != 1:
        raise SystemExit("gen/draw.py: the switches' resistor arrays are wired in %d orders; gen/sch.py draws one" % len(rows))
    return rows.pop()


def kicad_nets(path):
    """{(ref, pin): net name} from a netlist KiCad exported."""
    out = {}
    tree = sexp.parse(open(path).read())[0]
    for nets in sexp.kids(tree, "nets"):
        for net in sexp.kids(nets, "net"):
            name = sexp.val(sexp.kid(net, "name"))
            for node in sexp.kids(net, "node"):
                out[(sexp.val(sexp.kid(node, "ref")), sexp.val(sexp.kid(node, "pin")))] = name
    return out


def compare(c, got):
    """The model against KiCad's netlist: every net's pins, its name, nothing else on it; every part, nothing more."""
    bad = []
    group = collections.defaultdict(set)
    for node, name in got.items():
        group[name].add(node)
    model = {(ref, p.num): inst.net.get(p.num) for ref, inst in c.parts.items() for p in inst.type.pins}
    for node in sorted(set(got) - set(model)):
        bad.append("%s pin %s is in KiCad's netlist and not in the model" % node)
    for node in sorted(set(model) - set(got)):
        bad.append("%s pin %s is in the model and not in KiCad's netlist" % node)
    for net, nodes in c.nets.items():
        names = sorted({str(got.get(n)) for n in nodes})
        if not nodes:
            continue
        if len(names) > 1:
            bad.append("%s is in pieces in the drawing: %s" % (net, " ".join(names)))
        elif names[0] != net:
            bad.append("%s is named %r in KiCad's netlist" % (net, names[0]))
        extra = set().union(*(group[n] for n in names)) - set(nodes)
        if extra:
            bad.append("%s is joined in the drawing to %s" % (net, " ".join("%s.%s" % n for n in sorted(extra))))
    for node, net in model.items():                      # a pin the model leaves open is alone on its net
        if net is None and node in got and len(group[got[node]]) > 1:
            bad.append("%s pin %s is open in the model and on %s in the drawing" % (node + (got[node],)))
    return bad


def tidy_reports(net, erc, top):
    """KiCad writes the time and this machine's paths into its reports: out with both."""
    txt = open(net).read()
    txt = re.sub(r'\(source "[^"]*"\)', '(source "%s")' % os.path.relpath(top, os.path.dirname(net)), txt, count=1)
    txt = re.sub(r'\(date "[^"]*"\)', '(date "%s")' % BI.DATE, txt)
    txt = txt.replace(HW + os.sep, "../")
    share = os.path.dirname(kienv.share().rstrip("/"))
    txt = re.sub(r'\(uri "[^"]*/share/kicad/', '(uri "${KICAD10}/', txt).replace(share, "${KICAD10}")
    open(net, "w").write(txt)
    e = json.load(open(erc))
    e["date"], e["source"] = FIXED_DATE, os.path.relpath(top, os.path.dirname(erc))
    json.dump(e, open(erc, "w"), indent=2, sort_keys=True)
    open(erc, "a").write("\n")
    for f in (net, erc):
        hit = re.findall(r'/(?:home|Users|tmp|mnt)/[^"\s]*', open(f).read())
        if hit:
            raise SystemExit("gen/draw.py: %s still names a place on this machine: %s" % (os.path.relpath(f, ROOT), hit[0]))
    return e


def libraries(c, share):
    """The project's symbol library and the two library tables; returns the footprints KiCad does not have."""
    os.makedirs(os.path.join(HW, "lib"), exist_ok=True)
    mine = sorted((lid.split(":", 1)[1], node) for lid, (node, pins) in kisch.SYMS._sym.items() if lid.startswith(NAME + ":"))
    open(os.path.join(HW, "lib", NAME + ".kicad_sym"), "w").write(kisch.library_text(mine))
    open(os.path.join(HW, "sym-lib-table"), "w").write(
        '(sym_lib_table\n\t(version 7)\n\t(lib (name "%s") (type "KiCad") (uri "${KIPRJMOD}/lib/%s.kicad_sym") (options "") '
        '(descr "Every symbol this board uses; written by gen/draw.py"))\n)\n' % (NAME, NAME))
    fplibs = sorted({sch.foot(i.type).split(":")[0] for i in c.parts.values() if sch.foot(i.type)})
    row = '\t(lib (name "%s") (type "KiCad") (uri "%s/%s.pretty") (options "") (descr "%s"))\n'
    open(os.path.join(HW, "fp-lib-table"), "w").write("(fp_lib_table\n\t(version 7)\n" + "".join(
        row % (l, "${KIPRJMOD}/lib" if l == NAME else "${KICAD10_FOOTPRINT_DIR}", l, "this board's" if l == NAME else "KiCad's own")
        for l in fplibs) + ")\n")
    pro = os.path.join(HW, NAME + ".kicad_pro")           # KiCad reads a project's own library tables only with this
    if not os.path.exists(pro):
        json.dump({"meta": {"filename": NAME + ".kicad_pro", "version": 3}, "schematic": {"legacy_lib_dir": "", "legacy_lib_list": []},
                   "libraries": {"pinned_footprint_libs": [], "pinned_symbol_libs": []}, "sheets": [], "text_variables": {}},
                  open(pro, "w"), indent=2)

    def path(f):
        lib_, name = f.split(":")
        base = os.path.join(HW, "lib", NAME + ".pretty") if lib_ == NAME else os.path.join(share, "footprints", lib_ + ".pretty")
        return os.path.join(base, name + ".kicad_mod")
    return ["%s: footprint %s is not in KiCad's libraries" % (i.ref, sch.foot(i.type)) for i in c.parts.values()
            if not sch.foot(i.type) or not os.path.exists(path(sch.foot(i.type)))]


def report(got, c, bad, warn, errors, words, overlaps, off):
    L = ["# The drawn schematic, checked", "", "Generated by `gen/draw.py`; do not edit.", "",
         "## The drawing against the model", "",
         "KiCad's exported netlist (`hardware/checks/netlist.net`: %d parts, %d nets, %d pins) compared with the circuit of "
         "`gen/circuit.py`, pin by pin and name by name: %s" % (
             len(c.parts), len(c.nets), len(got), "**the same.**" if not bad else "**%d differences:**" % len(bad)), ""]
    L += ["* " + b for b in bad]
    L += ["", "## KiCad's ERC", "", "`hardware/checks/erc.json`: **%d errors, %d warnings.**" % (len(errors), len(warn)), ""]
    L += ["* error, %s: %s (%s)" % e for e in errors]
    if warn:
        L += ["| warning | count | why it may stand |", "|---|---|---|"]
        for t, n in sorted(collections.Counter(w[0] for w in warn).items()):
            L.append("| %s | %d | %s |" % (t, n, EXPLAINED.get(t, "**not explained**")))
    if off:
        L += ["", "Checks that KiCad leaves off unless a project asks for them, and that were not run: " + "; ".join(off) + ". A label that "
              "stands once is usual here: every net carries one, so that KiCad's name for it is the model's."]
    L += ["", "## Text on the pages", "",
          "%d words on the plotted PDF; pairs that overlap (`tools/sch_text_check.py`): **%d**." % (words, len(overlaps)), ""]
    L += ["* " + o for o in overlaps] + [""]
    open(os.path.join(ROOT, "docs", "SCHEMATIC_CHECKS.md"), "w").write("\n".join(L).rstrip() + "\n")


def main():
    c = circuit.build()
    os.makedirs(BI.CHECKS, exist_ok=True)
    share = prepare(c)
    problems, pages = [], collections.OrderedDict((n, None) for n in SHEETS)
    for name in ["power"] + [n for n in SHEETS if n != "power"]:      # power first: ERC's flags stand there
        pages[name], p = draw_sheet(c, name, SHEETS[name])
        problems += p
    sheets = dict(SHEETS)
    left = [r for r in c.parts if r not in sch.DRAWN]
    stale = os.path.join(HW, "loose.kicad_sch")
    if left:                                             # parts new in the circuit: drawn plainly, so that the check holds
        print("drawn plainly on the sheet 'loose', no place on a sheet yet: " + " ".join(left))
        sheets["loose"] = LOOSE
        pages["loose"], p = draw_sheet(c, "loose", LOOSE)
        problems += p
    elif os.path.exists(stale):
        os.remove(stale)
    root, p = draw_root(c, sheets)
    problems += p
    for s in pages.values():
        s.save(HW, is_root=False)
    top = root.save(HW, is_root=True)
    bad = libraries(c, share) + ["the drawing: " + p for p in problems]
    kienv.run_cli(["sch", "upgrade", "--force", top])
    erc, net = os.path.join(BI.CHECKS, "erc.json"), BI.NETLIST
    kienv.run_cli(["sch", "erc", "--format", "json", "--severity-all", "--units", "mm", "-o", erc, top], ok=(0, 5))
    kienv.run_cli(["sch", "export", "netlist", "--format", "kicadsexpr", "-o", net, top])
    e = tidy_reports(net, erc, top)
    got = kicad_nets(net)
    bad += compare(c, got)
    items = [(v["type"], v.get("description", "") + ": " + "; ".join(i.get("description", "") for i in v.get("items", [])), sh.get("path", ""), v["severity"])
             for sh in e.get("sheets", []) for v in sh.get("violations", [])]
    errors, warn = [i[:3] for i in items if i[3] == "error"], [i[:3] for i in items if i[3] != "error"]
    words, overlaps = sch_text_check.check(top)
    bad += ["the PDF: " + o for o in overlaps]
    report(got, c, bad, warn, errors, words, overlaps, sorted(i["description"][0].lower() + i["description"][1:] if not i["description"].startswith("SPICE") else i["description"]
                                                                  for i in e.get("ignored_checks", [])))
    print("drawn %d sheets and the root: %d parts, %d nets, %d pins; KiCad's netlist and the model: %s" % (
        len(pages), len(c.parts), len(c.nets), len(got), "the same" if not bad else "%d DIFFERENCES" % len(bad)))
    for b in bad[:int(os.environ.get("DRAW_DIFFS", "20"))]:
        print("  DIFF  " + b)
    print("ERC: %d errors, %d warnings %s; %d words plotted, %d overlapping pairs" % (
        len(errors), len(warn), dict(collections.Counter(w[0] for w in warn)), words, len(overlaps)))
    for t, d, p in (errors + [w for w in warn if w[0] not in EXPLAINED])[:20]:
        print("  %s: %s (%s)" % (t, d, p))
    return 1 if bad or errors or any(w[0] not in EXPLAINED for w in warn) else 0


def preview(names):
    """The named sheets alone, into build/sch_preview, each plotted to a PNG to look at, and what done() found."""
    c = circuit.build()
    prepare(c)
    out = os.path.join(ROOT, "build", "sch_preview")
    os.makedirs(out, exist_ok=True)
    bad = 0
    for name in names:
        if name == "root":
            s, problems = draw_root(c, SHEETS)
        else:
            s, problems = draw_sheet(c, name, SHEETS[name] if name in SHEETS else LOOSE, root=False)
            s.filename = name + ".kicad_sch"
        path = s.save(out, is_root=True)
        pdf = os.path.join(out, name + ".pdf")
        kienv.run_cli(["sch", "export", "pdf", "-o", pdf, path])
        subprocess.check_call(["pdftoppm", "-r", "110", "-png", "-singlefile", pdf, os.path.join(out, name)])
        problems += sch_text_check.check(path)[1]
        for p in problems:
            print("  " + p)
        bad += len(problems)
        print("%s: %d problems; build/sch_preview/%s.png" % (name, len(problems), name))
    return 1 if bad else 0


if __name__ == "__main__":
    if os.environ.get("PYTHONHASHSEED") != "0":           # sets of net names are walked: the same order on every run
        os.execve(sys.executable, [sys.executable] + sys.argv, dict(os.environ, PYTHONHASHSEED="0"))
    if "--only" in sys.argv:
        sys.exit(preview(sys.argv[sys.argv.index("--only") + 1:]))
    sys.exit(main())
