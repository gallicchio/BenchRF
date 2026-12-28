#!/usr/bin/env python3
"""The manufacturing release, for JLCPCB: everything to upload, in one folder.

    python3 mfg/make_release.py [--boards N] [--assembled N] [--refresh] [--jacks-at-jlcpcb] [--replace-uploaded]

--boards is the number of bare boards ordered (JLCPCB's minimum, 5), --assembled how many of them JLCPCB fits parts to (3;
their minimum is 2). Writes mfg/release_jacks_by_hand/, the only release
(ignored by git: built again on the day of the order):

    BenchRF_gerbers.zip              Gerbers and drill files, IMPEDANCE_TABLE.txt, ASSEMBLY_REQUEST.txt and its drawing
    BenchRF_bom.csv                  one line per LCSC code
    BenchRF_cpl_jlcpcb_upload.csv    the placements to upload: turned and moved to JLCPCB's own drawings of the parts
    BenchRF_cpl_kicad_native.csv     the same as KiCad has them, for reference: not uploaded
    PLACEMENT_CHECKS.txt             the parts to look at in JLCPCB's placement preview
    FOOTPRINT_CHECK.txt              each part's land pattern at JLCPCB against the board's copper
    BenchRF_assembly_*.pdf           every designator
    cost_estimate.csv                stock and price per code, with the time asked
    FABRICATION_NOTES.txt            JLCPCB's order form line by line (mfg/order_form.py), and the total

JLCPCB leaves the 24 edge jacks off (no parts, no placements, a request that their pads stay bare): Jason buys and solders them, and
JACKS_BY_HAND.txt says what to buy and how. --jacks-at-jlcpcb makes the files as if JLCPCB fitted them, for a question to JLCPCB. They go to
build/release_jacks_at_jlcpcb/, away from what is uploaded.

Once the files are uploaded (SUBMITTED or ORDERED in tools/consign_check.py) it leaves them alone and stops, but with --replace-uploaded.

If JLCPCB has too few of a part, the folder gets 00_STOP_DO_NOT_UPLOAD.txt, the notes begin with it, and the exit code is 1.

It stops if a part has no code, a code's description disagrees with the schematic's value or package, the board has no filled
zones, the rule check is not clean, a part wants a hole that the board lacks, JLCPCB's drawing of a part cannot be read and
nobody has compared it by hand (READ_BY_HAND), a rating is below what the circuit asks (ratings()), the Gerber job file has
another stack-up than gen/stack.py, or the notes do not follow the order form or the zip lacks the impedance table (tools/check_order_notes.py). After GPiBridge's mfg/make_release.py.
"""
import argparse, collections, csv, datetime, json, math, os, re, shutil, subprocess, sys, zipfile
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "gen"))
import kienv, jlc_api, jlc_rotation, consign_check  # noqa: E401
import check_order_notes, order_form as OF  # noqa: E401
import circuit as CI
import board_info as BI
import stack as ST
import rfplan as RP
from sexp import parse, kids, kid, val

NAME = BI.NAME
PCB = BI.PCB
NETLIST = BI.NETLIST
OUT = BI.RELEASE
GERBER_LAYERS = ("F.Cu,In1.Cu,In2.Cu,In3.Cu,In4.Cu,B.Cu,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts")
NOT_PARTS = ("TP", "H", "FID")                        # bare pads and holes: nothing to place
# JLCPCB publishes no land pattern for these: what was compared instead, by a person or in a review
READ_BY_HAND = {"C42394535": "the jack: gen/launch_geom.py's land is Amphenol's own drawing, 132322",
                "C49655028": "a 0402 resistor on the same land as every other one",
                "C2079459": "ERJ2RK, a 0402 resistor of 1.00 x 0.50 mm (its data sheet, 2026-12-23) on the same land as every other one"}
HAND = {}                                      # ref: why. The 24 edge jacks, but with --jacks-at-jlcpcb: main()


def run(args):
    return kienv.run_cli(args)


# ---------------------------------------------------------------------------
def components():
    """Every part, from the board (where and which way) and the netlist (its
    LCSC code), classed smt / hand / none."""
    doc = parse(open(NETLIST, encoding="utf-8").read())[0]
    code, value = {}, {}
    for c in kids(kid(doc, "components"), "comp"):
        ref = val(kid(c, "ref"))
        value[ref] = val(kid(c, "value"))
        fl = kid(c, "fields")
        for f in kids(fl, "field") if fl else []:
            if val(kid(f, "name")) == "LCSC" and len(f) > 2:
                code[ref] = val(f, 2)
    os.makedirs(os.path.join(ROOT, "build"), exist_ok=True)
    pos = os.path.join(ROOT, "build", "pos_%d.csv" % os.getpid())       # its own: of two releases at once one read the other's half-written file (DroneSAR, 2026-12-26)
    run(["pcb", "export", "pos", "--format", "csv", "--units", "mm", "--side", "both",
         "--use-drill-file-origin", "-o", pos, PCB])
    rows = []
    with open(pos, encoding="utf-8") as f:
        placed = list(csv.DictReader(f))
    os.remove(pos)
    for r in placed:
        ref = r["Ref"]
        if ref.startswith(NOT_PARTS) and re.match(r"^(TP|H|FID)\d+$", ref):
            cls = "none"
        elif r["Package"].startswith("Boot_Pads"):
            cls = "none"                        # rev B's BOOT: two bare pads, bridged with tweezers
        elif ref in HAND:
            cls = "hand"
        elif not code.get(ref):
            cls = "nocode"
        else:
            cls = "smt"
        rows.append(dict(ref=ref, value=value.get(ref, r["Val"]), fp=r["Package"], lcsc=code.get(ref, ""),
                         x=float(r["PosX"]), y=float(r["PosY"]), rot=float(r["Rot"]) % 360.0,
                         side=r["Side"], cls=cls))
    rows.sort(key=lambda r: (re.sub(r"\d+", "", r["ref"]), int(re.sub(r"\D", "", r["ref"]) or 0)))
    return rows


def write_bom(rows):
    smt = [r for r in rows if r["cls"] == "smt"]
    by = collections.defaultdict(list)
    for r in smt:
        by[r["lcsc"]].append(r)
    with open(os.path.join(OUT, NAME + "_bom.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
        for c, group in sorted(by.items(), key=lambda kv: (-len(kv[1]), kv[0])):
            values = list(dict.fromkeys(g["value"] for g in group))      # J3 "SWD" and J4 "UART": one part
            w.writerow(["/".join(values), ",".join(g["ref"] for g in group), group[0]["fp"], c])
    with open(os.path.join(OUT, "hand_solder.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Designator", "Value", "Footprint", "Why"])
        for r in rows:
            if r["cls"] == "hand":
                w.writerow([r["ref"], r["value"], r["fp"], HAND[r["ref"]]])
    return smt, by


def datum_shift(r, fits):
    """How far to move one placement in the JLCPCB CPL (x right, y up, mm).

    JLCPCB puts THEIR library part's origin at the CPL's position.  Where that
    is not KiCad's origin, the part lands off its pads by the difference:
    every USB-C so far, 1.3-1.6 mm towards its pad row, hanging off the board
    in the preview until moved by hand.  mfg/footprint_check.py fits their
    land pattern onto ours and finds where their origin sits in our footprint
    (dx, dy); here that point is carried onto the board.  Only past
    DATUM_OK, and only when the fit is good, so fitting noise moves nothing."""
    import footprint_check as FC
    fit = fits.get((r["lcsc"], r["side"] == "bottom"))
    if not fit or math.hypot(fit["dx"], fit["dy"]) <= FC.DATUM_OK or fit["worst"] > FC.LAND_OK:
        return 0.0, 0.0
    if r["side"] != "top":
        raise SystemExit("FAILED: %s has a datum offset on the bottom side, which this does not handle" % r["ref"])
    a = math.radians(r["rot"])                   # KiCad: counter-clockwise, in a y-down world
    sx = fit["dx"] * math.cos(a) + fit["dy"] * math.sin(a)
    sy = -fit["dx"] * math.sin(a) + fit["dy"] * math.cos(a)
    return round(sx, 3), round(-sy, 3)           # the CPL's y points up


def correction(r, fits):
    """(degrees, how it is known): a reading from a preview or a built board first, else JLCPCB's own drawing laid on ours by
    pin number (mfg/footprint_check.py)."""
    deg, conf, why = jlc_rotation.correction(r["fp"], r["lcsc"])
    if conf not in ("none", "unknown", "") and (deg or conf != "predicted") and why:
        return deg, conf
    fit = fits.get((r["lcsc"], False))
    return ((360 - fit["deg"]) % 360, "by pin number") if fit else (deg, "NOT KNOWN")


def write_cpl(smt, fits):
    unchecked = collections.OrderedDict()           # LCSC code -> its placements, never seen in a preview
    moved = []                                      # (row, dx, dy): placements moved to JLCPCB's origin
    for name, corrected in ((NAME + "_cpl_jlcpcb_upload.csv", True), (NAME + "_cpl_kicad_native.csv", False)):
        with open(os.path.join(OUT, name), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
            for r in smt:
                rot = (r["rot"] + correction(r, fits)[0]) % 360 if corrected else r["rot"]
                x, y = r["x"], r["y"]
                if corrected:
                    # a part on the back counts as unchecked even where its correction was read on
                    # top (rev A placed nothing on the back): there the mirror rule applies too
                    if not jlc_rotation.checked(r["fp"], r["lcsc"]) or (
                            r["side"] == "bottom" and not jlc_rotation.symmetric(r["fp"])):
                        unchecked.setdefault(r["lcsc"], []).append(r)
                    dx, dy = datum_shift(r, fits)
                    if dx or dy:
                        moved.append((r, dx, dy))
                        x, y = x + dx, y + dy
                w.writerow([r["ref"], "%.3fmm" % x, "%.3fmm" % y, r["side"].capitalize(), "%g" % rot])
    return unchecked, moved


def placement_checks(rows, unchecked, fits, moved):
    """What to look at in JLCPCB's 'Confirm parts placement' preview, part by part.
    `fits` is mfg/footprint_check.py's FITS: the turn that laid JLCPCB's drawing
    of each part on our footprint, by pin number, printed as a cross-check."""
    L = ["%s rev %s: PLACEMENT CHECKS for JLCPCB's preview" % (NAME, BI.REV), ""]
    if moved:
        L += ["MOVED in %s_cpl_jlcpcb_upload.csv to where JLCPCB's library puts the part's" % NAME,
              "origin (their drawing's zero is not KiCad's; FOOTPRINT_CHECK.txt's 'datum').  In the",
              "preview each should sit squarely on its pads.  If one sits off them by about the same",
              "distance the other way, their library has changed: say so, and it goes into the code.", ""]
        for r, dx, dy in moved:
            L.append("  %-6s %-10s %-44s moved (%+.3f, %+.3f) mm (x right, y up)"
                     % (r["ref"], r["lcsc"], r["fp"][:44], dx, dy))
        L.append("")
    L += [
         "The CPL's rotations are KiCad's plus mfg/jlc_rotation.py's corrections.  Any part",
         "listed below has not yet been seen right in a preview: its correction is PREDICTED",
         "from JLCPCB's own drawing of the part, by pin number or by polarity mark",
         "(jlc_rotation.py says how; the method has been right on every top-side part read",
         "so far, GPiBridge's eleven included).  In the preview, check each one's pin 1 or",
         "polarity mark (JLCPCB's dot) against the board, write down any part that is wrong",
         "and by how much, and put what you saw into jlc_rotation.py.", "",
         "Not yet seen right in a preview:"]
    look = {
        "RP2350A_QFN-60_7x7mm_P0.4mm_RPi": "pin 1 at the bottom-right corner (the chip is turned 180), by the silk dot",
        "SOIC-20W_7.5x12.8mm_P1.27mm": "pin 1 bottom left, by the silk triangle; U2 and U3 face the same way",
        "SOT-23": "pin 1 by the silk triangle",
        "SOT-23-3": "pin 1 by the silk triangle",
        "LED_0805_2012Metric": "cathode (pad 1) to the LEFT, inside the silk bracket",
        "L_Abracon_AOTA-B201610_RPi": "the white dot on the RIGHT pad (pad 1, +1V1), by the silk dot, as on "
                                      "Raspberry Pi's own boards",
        "JST_SH_BM03B-SRSS-TB_1x03-1MP_P1.00mm_Vertical": "the opening faces up; pin 1 at the top, by the silk step",
    }
    for code, group in unchecked.items():
        fp = group[0]["fp"]
        if fp.startswith("Crystal_SMD_3225-4Pin"):
            look[fp] = "its long side runs %s. A quarter turn would still touch all four pads, and the chip would have no clock" % (
                "up and down" if group[0]["rot"] % 180 == 90 else "from left to right")
        (corr, conf), why = correction(group[0], fits), jlc_rotation.correction(fp, code)[2]
        L.append("  %-8s %-12s %-10s %s" % (", ".join(g["ref"] for g in group),
                                          "/".join(dict.fromkeys(g["value"] for g in group)), code, fp))
        L.append("      correction %d (%s)%s" % (corr, conf, ": " + why if why else ""))
        if group[0]["side"] == "bottom":
            L.append("      ON THE BACK: KiCad's angle is mirrored first (180 - angle: jlc_rotation.BOTTOM_FLIP,")
            L.append("      read on ECP5-2ADC-2DAC's back), then corrected; JLCPCB's bottom preview shows it")
        fit = fits.get((code, group[0]["side"] == "bottom"))
        if fit:
            turn = "as drawn" if fit["deg"] == 0 else ("turned 180" if fit["deg"] == 180 else
                                                       "turned %d clockwise" % fit["deg"])
            by_pins = (360 - fit["deg"]) % 360
            L.append("      JLCPCB's drawing lies on ours %s (by pin number, %d pads, worst %.2f mm): %s"
                     % (turn, fit["n"], fit["worst"],
                        "agrees" if by_pins == corr else "would say %d, see above" % by_pins))
        else:
            L.append("      JLCPCB has no drawing of it: the preview shows no part. Fitted by hand; it goes on one way only, the")
            L.append("      threaded end off the board (the assembly remark says so)")
        if fp in look:
            L.append("      look for: %s" % look[fp])
    if not unchecked:
        L.append("  (none: every polarized part's rotation has been read in a preview)")
    read = [r["ref"] for r in rows if r["cls"] == "smt" and not jlc_rotation.symmetric(r["fp"])
            and jlc_rotation.checked(r["fp"], r["lcsc"]) and r["side"] != "bottom"]
    L += ["", "Read right in a preview already: " + " ".join(sorted(read, key=lambda x: (re.sub(r"\d+", "", x),
                                                                                       int(re.sub(r"\D", "", x) or 0)))),
          "No orientation to get wrong (two pads, or symmetric): " + ", ".join(
              sorted({r["fp"] for r in rows if r["cls"] == "smt" and jlc_rotation.symmetric(r["fp"])}))]
    open(os.path.join(OUT, "PLACEMENT_CHECKS.txt"), "w").write("\n".join(L) + "\n")
    return L


def export_gerbers(papers):
    """papers: what goes into the zip beside the Gerbers, {name: a function that writes it to a path}."""
    gerb = os.path.join(OUT, "gerbers")
    if os.path.isdir(gerb):
        shutil.rmtree(gerb)
    os.makedirs(gerb)
    run(["pcb", "export", "gerbers", "-o", gerb, "--layers", GERBER_LAYERS, "--no-protel-ext",
         "--subtract-soldermask", "--use-drill-file-origin", PCB])
    run(["pcb", "export", "drill", "-o", gerb + os.sep, "--format", "excellon", "--drill-origin", "plot",
         "--excellon-units", "mm", "--excellon-zeros-format", "decimal", "--excellon-separate-th",
         "--generate-map", "--map-format", "gerberx2", PCB])
    zpath = os.path.join(OUT, NAME + "_gerbers.zip")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for fn in sorted(os.listdir(gerb)):
            z.write(os.path.join(gerb, fn), fn)
        for fn, write in papers.items():
            write(os.path.join(OUT, fn))
            z.write(os.path.join(OUT, fn), fn)
    for side, layers, mirror in (("top", "F.Fab,F.Silkscreen,Edge.Cuts", False),
                                 ("bottom", "B.Fab,B.Silkscreen,Edge.Cuts", True)):
        p = os.path.join(OUT, "%s_assembly_%s.pdf" % (NAME, side))
        run(["pcb", "export", "pdf", "-o", p, "--layers", layers, "--mode-single", "--exclude-value"]
            + (["--mirror"] if mirror else []) + [PCB])
    return zpath


# ---------------------------------------------------------------------------
PKG = {"R_0402_1005Metric": "0402", "C_0402_1005Metric": "0402", "C_0603_1608Metric": "0603",
       "R_0402_RPi": "0402", "C_0402_RPi": "0402", "C_0402_RPi_wide": "0402", "LED_0805_2012Metric": "0805"}
UNIT = {"p": ["pF"], "n": ["nF"], "u": ["uF", "µF"], "r": ["Ω"], "k": ["kΩ"], "m": ["MΩ"],
        "uh": ["uH", "µH"]}


def code_value_check(smt, refresh):
    """Every code's JLCPCB description must carry the schematic's value and
    package.  Returns the offenders, and the parts that could not be asked."""
    seen, bad, unasked = set(), [], []
    for r in smt:
        key = (r["lcsc"], r["value"], r["fp"])
        if key in seen:
            continue
        seen.add(key)
        try:
            p, ts = jlc_api.by_code(r["lcsc"], refresh=refresh)
        except Exception as e:
            unasked.append("%s (%s): %s" % (r["lcsc"], r["value"], e))
            continue
        if not p:
            bad.append("%s (%s): JLCPCB does not know it" % (r["lcsc"], r["value"]))
            continue
        desc = " ".join(str(p.get(k) or "") for k in ("describe", "componentModelEn", "componentSpecificationEn",
                                                     "componentTypeEn", "erpComponentName")).lower()
        want = PKG.get(r["fp"])
        if want and want not in desc:
            bad.append("%s (%s %s): JLCPCB says %s" % (r["lcsc"], r["value"], want, desc[:80]))
            continue
        v = r["value"].lower().replace("µ", "u")
        m = re.match(r"^([\d.]+)\s*(p|n|u|k|m|uh)?(\b|$)", v)
        if r["fp"].startswith(("R_", "C_")) and m:
            num, u = m.group(1), (m.group(2) or "r")
            units = UNIT["uh" if u == "uh" else u] if not r["fp"].startswith("C_") or u != "r" else ["F"]
            if r["fp"].startswith("C_"):
                units = {"p": ["pF"], "n": ["nF"], "u": ["uF", "µF"]}.get(u, ["F"])
            if not any((num + sep + un).lower() in desc for un in units for sep in ("", " ")):
                bad.append("%s (%s): JLCPCB says %s" % (r["lcsc"], r["value"], desc[:80]))
    return bad, unasked


OHM = {"r": 1.0, "k": 1e3, "m": 1e6}
JACK_DC = 25.0                                  # V: what a jack may carry (gen/board_info.py)
STANDARDS = ("49R9 0.1%", "100R 0.1%", "24R9", "16R5")     # they end RF: what they must stand at 70 C is in gen/lib.py's note


def asked(value):
    """A value as the schematic writes it, in ohm or farad: 4k7, 24R9, 1M1, 100n, 4u7, 10n 50V, 4x10k."""
    v = value.split()[0].lower().split("x")[-1]
    m = re.match(r"^(\d+)([rkmpnu])(\d*)$", v)
    if not m:
        return None
    x = float(m.group(1) + "." + (m.group(3) or "0"))
    return x * (OHM.get(m.group(2)) or {"p": 1e-12, "n": 1e-9, "u": 1e-6}[m.group(2)])


def stated(desc, unit):
    """The same out of JLCPCB's description: '4.7kΩ', '470mΩ', '10nF'."""
    m = re.search("([\\d.]+)\\s*([kMm]?)Ω" if unit == "ohm" else "([\\d.]+)\\s*([pnuµ])F\\b", desc)
    return m and float(m.group(1)) * {"": 1.0, "m": 1e-3, "k": 1e3, "M": 1e6, "p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6}[m.group(2)]


def volts_on(ref, C):
    """The most DC a two-pin part can have across it."""
    jacks = {n for n, _ in CI.JACK_NETS.values()}
    nets = set(C.parts[ref].net.values())
    return JACK_DC if nets & jacks else 5.5 if nets & {"VBUS", "VLED"} else 3.6


def ratings(smt, C=None, ask=None):
    """Value, tolerance, voltage, dielectric and power of every resistor and capacitor, from JLCPCB's own description of the code
    ordered. Returns the offenders."""
    C, ask, bad, done = C or CI.build(), ask or (lambda c: jlc_api.by_code(c)[0]), [], {}
    for r in smt:
        kind = {"R_": "ohm", "C_": "farad"}.get(r["fp"][:2])
        if not kind:
            continue
        d = done.setdefault(r["lcsc"], (ask(r["lcsc"]) or {}).get("describe") or "")
        want, got = asked(r["value"]), stated(d, kind)
        say = lambda t: bad.append("%s %s (%s): %s; JLCPCB says %s" % (r["ref"], r["value"], r["lcsc"], t, d[:90]))        # noqa: E731,B023
        if want is None or got is None or abs(got / want - 1) > 1e-6:
            say("the value reads %s, the schematic asks %s" % (got, want))
            continue
        tol = re.search("\u00b1([\\d.]+)%", d)
        most = 0.1 if "0.1%" in r["value"] else 5.0 if r["fp"].startswith("R_Array") else 1.0 if kind == "ohm" else 20.0
        if not tol or float(tol.group(1)) > most:
            say("tolerance over %g %%" % most)
        if kind == "farad":
            v = re.search(r"(?<![\d.])([\d.]+)V\b", d)
            need = volts_on(r["ref"], C) * (2.0 if want > 0.5e-6 else 1.3)     # a large X5R loses half its value near its rating
            if not v or float(v.group(1)) < min(need, 10.0 if need < 12 else need):
                say("rated under %.0f V" % need)
            if want < 0.9e-9 and "C0G" not in d or want >= 0.9e-9 and not re.search("X[57]R|C0G", d):
                say("dielectric")
        elif r["value"] in STANDARDS:
            mw = re.search(r"([\d.]+)mW", d)
            if not mw or float(mw.group(1)) < (63 if r["value"] == "100R 0.1%" else 100):      # Vishay's sheet: 105 mW in "power" operation
                say("power")
    return bad


def job_file(gerb):
    """The Gerber job file's stack-up and revision against gen/stack.py's."""
    d = json.load(open(os.path.join(gerb, NAME + "-job.gbrjob"), encoding="utf-8"))
    got = [round(q["Thickness"], 4) for q in d["MaterialStackup"] if q["Type"] in ("Copper", "Dielectric")]
    want = [t for _, _, t in ST.STACKUP]
    g = d["GeneralSpecs"]
    if got != want or g["Finish"] != "ENIG" or g["ProjectId"]["Revision"] != BI.REV:
        raise SystemExit("FAILED: the Gerber job file says stack-up %s, finish %s, revision %s" % (got, g["Finish"], g["ProjectId"]["Revision"]))


def drilled(gerb):
    """Holes in the two drill files, by tool: {(file, mm): holes}."""
    out = collections.Counter()
    for fn in sorted(os.listdir(gerb)):
        if fn.endswith(".drl"):
            tools, now = {}, None
            for l in open(os.path.join(gerb, fn), encoding="utf-8"):
                m = re.match(r"T(\d+)C([\d.]+)", l)
                if m:
                    tools[m.group(1)] = float(m.group(2))
                elif re.match(r"T\d+\s*$", l):
                    now = tools.get(l.strip()[1:])
                elif l.startswith("X") and now:
                    out[(fn.split("-")[-1][:-4], now)] += 1
    return out


def pad_counts():
    """Solder joints per part, (SMD pads, through-hole pads): JLCPCB charges assembly
    by the joint, and through-hole joints as hand work, with a fee of their own."""
    doc = parse(open(PCB, encoding="utf-8").read())[0]
    out = {}
    for fp in kids(doc, "footprint"):
        ref = next((val(p, 2) for p in kids(fp, "property") if val(p) == "Reference"), None)
        pads = kids(fp, "pad")
        smd = {val(p, 1) for p in pads if val(p, 2) == "smd"}
        # a plated hole numbered like an SMD pad is a via in that pad (the
        # RP2354A's exposed pad has nine), not a lead to solder
        out[ref] = (sum(1 for p in pads if val(p, 2) == "smd"),
                    sum(1 for p in pads if val(p, 2) == "thru_hole" and val(p, 1) not in smd))
    return out


def footprint_check(refresh):
    """Does each ordered part fit its copper?  JLCPCB's own land patterns
    (from EasyEDA) against the board; a part wanting a hole the board lacks
    stops the release."""
    import footprint_check as FC
    try:
        nbad, text = FC.report(os.path.join(OUT, NAME + "_bom.csv"), refresh, False)
    except Exception as e:
        return "not run: %s" % e, {}
    open(os.path.join(OUT, "FOOTPRINT_CHECK.txt"), "w").write("\n".join(text) + "\n")
    lost = [l.split()[1] for l in text if l.startswith("  ?  ")] + [text[i - 1].split()[1] for i, l in enumerate(text) if l.startswith("       NOFP")]
    unread = sorted(set(lost) - set(READ_BY_HAND))
    if unread:
        raise SystemExit("FAILED: no land pattern to compare for " + ", ".join(unread) + ": compare the data sheet's, then list it in READ_BY_HAND")
    hard = [l.strip() for l in text if l.startswith("       HOLE")]       # a problem line, not the legend
    if hard:
        raise SystemExit("FAILED: a part wants a hole the board does not have:\n  " + "\n  ".join(hard))
    import check_lands as CL                                              # and has every footprint been compared with something? gen/lands.json has what JLCPCB does not place
    wrong, said, _ = CL.check(CL.read(BI.PCB), json.load(open(os.path.join(ROOT, "gen", "lands.json"))), CL.reports([os.path.join(OUT, "FOOTPRINT_CHECK.txt")]))
    if wrong:
        raise SystemExit("FAILED: a footprint that does not fit its part, or that nothing has compared:\n  " + "\n  ".join(wrong))
    open(os.path.join(OUT, "FOOTPRINT_CHECK.txt"), "a").write("\nEvery footprint has been compared (tools/check_lands.py, gen/lands.json): " + said[0] + "\n")
    return ("no part wants a hole; %d note(s) to read; %d not at JLCPCB: %s"
            % (sum(1 for l in text if l.startswith(("       land", "       datum", "       PADS"))), len(set(lost)),
               "; ".join("%s, %s" % (c, READ_BY_HAND[c]) for c in sorted(set(lost))) or "none"), FC.FITS)


def drc_clean():
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "pcb_check.py")], capture_output=True, text=True)
    return r.returncode == 0, (r.stdout.strip().splitlines() or ["?"])[-1]


def filled_zones():
    return open(PCB, encoding="utf-8").read().count("(filled_polygon")


# what JLCPCB charges, read off this board's own quote page of 2026-12-28, 01:35: 5 boards of 200 x 84 mm (its rails in it), 3 assembled,
# $926.07 before duty and shipping, with $10.59 more for baking and depaneling. (line, US$ for 5, grows with the count)
PCB_LINES = (("engineering fee, six layers", 33.00, False), ("board", 10.90, True), ("confirm production file", 1.05, False),
             ("surface finish, ENIG", 18.50, True), ("stack-up fee, " + BI.STACKUP, 33.08, False), ("material", 3.73, True),
             ("impedance control", 33.08, False), ("vias of 0.2 mm", 18.63, True), ("4-wire Kelvin test, comes with them", 17.65, True))
# parts at the API's prices, no markup; $93.00 for 36 Extended codes; $13.10 for 3 boards of 2498 pads; by hand 3.61 + 0.50 (J51's legs)
FEES = dict(setup=25.75, stencil=8.27, feeder=93.00 / 36, smt_pad=13.10 / 3 / 2498, hand=3.61 + 0.50, packaging=0.51, depanel=2.65, bake=7.94)
DUTY, SHIPPING = 0.35, 50.0                             # collected by JLCPCB (DDP); UPS for the 1.17 kg of the quote, est. from $25.54 for 0.41 kg


STOP = "00_STOP_DO_NOT_UPLOAD.txt"


def money(smt, boards, assembled, refresh):
    """[(line, US$)] of an order, the total last; and per code its line for cost_estimate.csv."""
    k = boards / 5.0
    rows = [(n, v * k if grows else v) for n, v, grows in PCB_LINES]
    cnt = collections.Counter(r["lcsc"] for r in smt)
    parts, ext, lines, thin, short = 0.0, 0, [], [], []
    for c, n in sorted(cnt.items(), key=lambda t: -t[1]):
        p, ts = jlc_api.by_code(c, refresh=refresh)
        buy = max(n * assembled + int(p.get("lossNumber") or 0), int(p.get("leastPatchNumber") or 0))
        price, lt = jlc_api.unit_price(p, buy), jlc_api.library_type(p)
        free = min(int(p.get("stockCount") or 0), int(p.get("canPresaleNumber") if p.get("canPresaleNumber") is not None else 10 ** 9))
        ext += lt not in ("Basic", "Preferred")
        parts += price * buy
        if free < buy:
            short.append("%s %s: %d free, %d to buy (asked %s)" % (c, p.get("componentModelEn", ""), free, buy, ts[:16].replace("T", " "))
                         + ("; %s (%s) may take its place: step 3 below" % OF.INSTEAD[c][:2] if c in OF.INSTEAD else ""))
        elif free < 3 * buy:
            thin.append("%s %s: %d free, %d to buy" % (c, p.get("componentModelEn", ""), free, buy))
        lines.append([c, n, lt, free, buy, "%.4f" % price, "%.2f" % (price * buy), ts, p.get("componentModelEn", "")])
    pads = pad_counts()
    smd = sum(pads.get(r["ref"], (2, 0))[0] for r in smt)
    F = FEES
    rows += [("assembly: setup and stencil, one side", F["setup"] + F["stencil"]), ("parts for %d boards" % assembled, parts),
             ("feeders, %d Extended codes" % ext, ext * F["feeder"]),
             ("placing %d pads a board" % smd, smd * F["smt_pad"] * assembled),
             ("hand work, packaging, rails off", F["hand"] + F["packaging"] + F["depanel"])]
    rows += [("baking", F["bake"])] if OF.bake(cnt)[1] == "Yes" else []
    rows = [(n, round(v, 2)) for n, v in rows]          # the total is of the lines as printed
    goods = sum(v for _, v in rows)
    rows += [("US duty, 35 % (JLCPCB collects it)", round(goods * DUTY, 2)), ("shipping, est.", SHIPPING)]
    return rows + [("TOTAL, without the charge for drilling", sum(v for _, v in rows))], lines, thin, ext, short


def notes(B, smt, by, boards, assembled, refresh, drc, nf, fp_verdict, zpath):
    names = zipfile.ZipFile(zpath).namelist()
    rows, lines, thin, ext, short = money(smt, boards, assembled, refresh)
    with open(os.path.join(OUT, "cost_estimate.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["LCSC", "a board", "library", "free stock", "to buy for %d" % assembled, "unit US$", "US$", "asked", "part"])
        w.writerows(lines)
    holes = drilled(os.path.join(OUT, "gerbers"))
    total = sum(holes.values())
    fill = sum(n for (kind, d), n in holes.items() if kind == "PTH" and d <= 0.3)       # vias, and the holes in the QFN-24s' centre pads
    paddle = 9 * sum(1 for r in smt if "QFN-24" in r["fp"])
    N = ["%s rev %s: the order at JLCPCB (written %s; design date %s)" % (NAME, BI.REV, datetime.date.today().isoformat(), BI.DATE), ""]
    if short:
        N += ["STOP. JLCPCB cannot fill this order for %d boards:" % assembled] + ["  " + t for t in short] + [""]
    if B.by_hand:
        N += ["THE %d SMA JACKS OF A BOARD ARE NOT IN THIS ORDER: bought elsewhere and soldered by hand (JACKS_BY_HAND.txt). JLCPCB leaves them off." % len(B.jacks), ""]
    else:
        N += ["BEFORE ORDERING, in writing from JLCPCB, with ASSEMBLY_REQUEST.txt and .png sent to them: that they fit the %d jacks %s" % (
             len(B.jacks), next(r["lcsc"] for r in smt if r["ref"] == "J1")),
         "   to the board's edge and solder them on both sides under Standard PCBA, top side, and at what price; and that the rails go on the two",
         "   short edges. The estimate below counts the jacks as hand joints; nobody has confirmed it.", ""]
    codes = collections.Counter(r["lcsc"] for r in smt)
    N += OF.lines(B, boards, assembled, fill, codes) + OF.after(B, smt, by, assembled, paddle)
    N += ["COST, US$, estimated for %d boards of which %d assembled; %d placements a board, %d codes, %d of them Extended" % (boards, assembled, len(smt), len(by), ext)]
    N += ["  %-46s %9.2f" % r for r in rows]
    N += ["  a working board: %.0f" % (rows[-1][1] / assembled), "  Fees: this board's own quote page of 2026-12-28. JLCPCB may add to it at its review (the assembly remark).",
          "  Not in it: the charge for drilling. %d holes are %.0f thousand a square metre, and over 150 thousand JLCPCB adds one, whose size its page" % (
              total, total / (RP.W * RP.H * 1e-6) / 1000),
          "  shows only as a picture. Read it off the cart.", ""]
    N += ["STOCK, asked %s: %s. Thin (less than three times what this order buys):" % (
        min(q[7] for q in lines)[:16].replace("T", " "), "%d SHORT, see the top" % len(short) if short else "enough of every part")]
    N += ["  " + t for t in thin] or ["  none"]
    N += [""]
    N += ["Holes by tool, mm: " + ", ".join("%s %g x %d" % (k[0], k[1], n) for k, n in sorted(holes.items())) + ".",
          "Checks passed: DRC clean (%s); %d filled zone polygons; every part has a code whose description matches its value and" % (drc, nf),
          "package; these notes follow JLCPCB's form of %s. Land patterns: %s (FOOTPRINT_CHECK.txt)." % (check_order_notes.FORM_DATE, fp_verdict),
          "In %s: %s" % (os.path.basename(zpath), ", ".join(names))]
    bad, unsure = check_order_notes.check("\n".join(N), names)
    bad += OF.dry("\n".join(N), codes)
    row = next((x for x in N if "Bake Components" in x), "")
    if len(OF.dry("\n".join(N).replace(row, row.replace("Yes", "No")), OF.MOIST)) != len(OF.MOIST):
        bad.append("the check on baking does not see its planted fault")
    if bad:
        raise SystemExit("FAILED: the notes do not follow JLCPCB's order form (mfg/order_form.py):\n  " + "\n  ".join(bad))
    open(os.path.join(OUT, "FABRICATION_NOTES.txt"), "w").write("\n".join(N) + "\n")
    return N + ["NOTE: " + x for x in unsure], short


def main(argv):
    global OUT
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    ap.add_argument("--boards", type=int, default=5)
    ap.add_argument("--assembled", type=int, default=3)
    ap.add_argument("--refresh", action="store_true", help="ask again for the parts' descriptions and drawings too")
    ap.add_argument("--jacks-at-jlcpcb", action="store_true", help="as if JLCPCB fitted the jacks, into build/: not to be uploaded")
    ap.add_argument("--replace-uploaded", action="store_true", help="although the files in the folder are the ones that JLCPCB has")
    a = ap.parse_args(argv)                                             # a word it does not know stops it here, before the folder is emptied
    by_hand, boards, assembled, refresh = not a.jacks_at_jlcpcb, a.boards, a.assembled, a.refresh
    if not by_hand:
        OUT = os.path.join(ROOT, "build", "release_jacks_at_jlcpcb")
    sent = consign_check.ORDERED or consign_check.SUBMITTED
    if by_hand and sent and not a.replace_uploaded:
        raise SystemExit("STOPPED, nothing touched: the files in %s are the ones that JLCPCB has.\n  Submitted: %s\n  For a new order in its place: --replace-uploaded" % (os.path.relpath(OUT, ROOT), sent))
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    B = OF.Board(by_hand)
    if by_hand:
        HAND.update({r: "SMA edge jack, Amphenol RF 132322: JACKS_BY_HAND.txt" for r in B.jacks})
    nf = filled_zones()
    if not nf:
        raise SystemExit("FAILED: the board file has no filled zones (run gen/board.py)")
    ok, drc = drc_clean()
    if not ok:
        raise SystemExit("FAILED: DRC is not clean: %s (tools/pcb_check.py)" % drc)
    rows = components()
    nocode = [r["ref"] for r in rows if r["cls"] == "nocode"]
    if nocode:
        raise SystemExit("FAILED: parts without an LCSC code: %s" % ", ".join(nocode))
    smt, by = write_bom(rows)
    jlc_api.fresh(by)                                                   # stock and prices are of this hour, whatever the cache holds
    bad, unasked = code_value_check(smt, refresh)
    bad += ratings(smt)
    if bad or unasked:
        raise SystemExit("FAILED: LCSC codes that do not match the schematic, or were not answered for:\n  " + "\n  ".join(bad + unasked))
    fp_verdict, fits = footprint_check(refresh)          # before the CPL: it says where JLCPCB's origins are
    unchecked, moved = write_cpl(smt, fits)
    code = next((r["lcsc"] for r in smt if r["ref"] in B.jacks), None)
    text = lambda t: lambda path: open(path, "w").write(t)              # noqa: E731
    zpath = export_gerbers({"IMPEDANCE_TABLE.txt": text(OF.impedance_table(B)), "ASSEMBLY_REQUEST.txt": text(OF.assembly_request(B, code)),
                                    "ASSEMBLY_REQUEST.png": lambda path: OF.drawing(B, path)})
    if by_hand:
        text(OF.jacks_by_hand(B, assembled))(os.path.join(OUT, "JACKS_BY_HAND.txt"))
    job_file(os.path.join(OUT, "gerbers"))
    placement_checks(rows, unchecked, fits, moved)
    N, short = notes(B, smt, by, boards, assembled, refresh, drc, nf, fp_verdict, zpath)
    if short:                                                           # sorted first in the folder, for who opens it without the notes
        text("DO NOT UPLOAD ANYTHING FROM THIS FOLDER. JLCPCB cannot fill this order for %d boards:\n\n  %s\n\n%s" % (assembled, "\n  ".join(short), "" if by_hand else
             "The order, without the jacks, is in mfg/release_jacks_by_hand/:\n"
             "    python3 mfg/make_release.py --boards %d --assembled %d\n" % (boards, assembled)))(os.path.join(OUT, STOP))
    mask = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "mask_dams.py"), zpath], capture_output=True, text=True)      # as plotted; it reads the colour in the notes
    if mask.returncode:
        text("DO NOT UPLOAD ANYTHING FROM THIS FOLDER. The solder mask as plotted breaks JLCPCB's limits:\n\n" + mask.stdout + mask.stderr)(os.path.join(OUT, STOP))
        raise SystemExit("FAILED: the solder mask as plotted:\n" + mask.stdout + mask.stderr)
    plot = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "plotted.py"), zpath], capture_output=True, text=True)        # what the fab's needles would say
    if plot.returncode:
        text("DO NOT UPLOAD ANYTHING FROM THIS FOLDER. The files as plotted are not the circuit, or break a limit:\n\n" + plot.stdout + plot.stderr)(os.path.join(OUT, STOP))
        raise SystemExit("FAILED: the files as plotted (tools/plotted.py):\n" + plot.stdout + plot.stderr)
    pads = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "pad_overlap.py"), zpath], capture_output=True, text=True)    # sizes and turns, which footprint_check.py does not ask
    if pads.returncode:
        text("DO NOT UPLOAD ANYTHING FROM THIS FOLDER. A pad does not lie on the part's land:\n\n" + pads.stdout + pads.stderr)(os.path.join(OUT, STOP))
        raise SystemExit("FAILED: the pads by area (tools/pad_overlap.py):\n" + pads.stdout + pads.stderr)
    print("\n".join(N))
    print(mask.stdout.strip().split("\n")[-1])
    print(pads.stdout.strip().split("\n")[-1])
    print("as plotted: " + "; ".join(l.split("  [")[0].replace("  ", " ").strip() for l in plot.stdout.splitlines() if "  [" in l))
    print("release in", os.path.relpath(OUT, ROOT))
    if short:
        raise SystemExit("FAILED: JLCPCB is short of parts for %d boards (the release is written, but do not order it):\n  %s" % (assembled, "\n  ".join(short)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
