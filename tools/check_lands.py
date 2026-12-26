#!/usr/bin/env python3
"""Has anything compared this footprint with the part that will stand on it? Asked of every footprint, none passed over.

    python3 check_lands.py BOARD.kicad_pcb TABLE.json [--report FOOTPRINT_CHECK.txt ...]
    python3 check_lands.py NEW.kicad_mod   TABLE.json                       the moment a footprint is drawn or copied; a .pretty folder does too
    python3 check_lands.py BOARD.kicad_pcb TABLE.json --todo                rows to fill in for what nothing has compared
    python3 check_lands.py --self-test

A footprint with pads needs one witness, or the check fails and names it:

  a report    a line of footprint_check.py that names the LCSC code and the package of JLCPCB's land pattern which it laid on the pads.
              A "?" in place of either (a part sent in, a part they have no drawing of) compared nothing, and is no witness. What a
              "!!" line found is that script's to fail on, not asked here. A code without a drawing, on a footprint that was compared
              for another code, is printed and passes.
  a row       in TABLE.json, under the footprint's name (* and ? as in file names), one of
      {"source": "206617A figure 6.1", "terminals": [["1", x, y, w, h], ["2", x, y, w, h, "pin"], ...]}
              the part's own terminals from its maker's OUTLINE drawing (not from the land pattern the footprint was drawn from),
              seen from above in the footprint's frame: mm, x to the right, y down, centre and size. "pin" goes through a hole.
              A contact must lie on copper of the face that the part stands on; "B" as a sixth entry asks for the other face (the lower
              legs of an edge-launch jack, a card edge).
              "min": 0.8 with a "why" lowers the share of a terminal that must lie on copper (0.95).
      {"nothing_soldered": "why"}     test pads, fiducials, a cable that clips on
      {"excused": "why"}              looked at in another way; printed in every run

A row that matches no footprint fails too (but not when one .kicad_mod is asked): a renamed footprint must not lose its check. Standard library only; reads the file as text.
"""
import argparse, fnmatch, json, math, os, re, sys

TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|[()]|[^\s()"]+')
SHARE = 0.95


def tree(text, at):
    """The s-expression that opens at `at`, as nested lists, and where it ends."""
    stack = []
    for m in TOKEN.finditer(text, at):
        t = m.group()
        if t == "(":
            stack.append([])
        elif t == ")":
            done = stack.pop()
            if not stack:
                return done, m.end()
            stack[-1].append(done)
        else:
            stack[-1].append(t[1:-1] if t[0] == '"' else t)
    raise ValueError("the file ends inside a footprint")


def kids(node, key):
    return [k for k in node if isinstance(k, list) and k and k[0] == key]


def nums(node, key, default):
    k = kids(node, key)
    return [float(v) for v in k[0][1:] if isinstance(v, str) and re.fullmatch(r"-?[\d.]+(e-?\d+)?", v)] if k else default


def read(path):
    """[(name, reference, on the back, pads)]; a pad is (number, kind, shape, x, y, angle, w, h, drill, polygons, faces) in the footprint's frame."""
    files = sorted(os.path.join(path, f) for f in os.listdir(path) if f.endswith(".kicad_mod")) if os.path.isdir(path) else [path]
    out = []
    for f in files:
        text, at = open(f, encoding="utf-8").read(), 0
        while True:
            m = re.compile(r"\((?:footprint|module)\s").search(text, at)
            if not m:
                break
            fp, at = tree(text, m.start())
            turn = (nums(fp, "at", [0, 0]) + [0, 0, 0])[2] if f.endswith(".kicad_pcb") else 0
            ref = next((p[2] for p in kids(fp, "property") if p[1] == "Reference"), "")
            pads = []
            for p in kids(fp, "pad"):
                x, y, a = (nums(p, "at", [0, 0]) + [0])[:3]
                w, h = nums(p, "size", [0, 0])[:2]
                d = nums(p, "drill", [])
                polys = [[(float(q[1]), float(q[2])) for q in kids(kids(g, "pts")[0], "xy")] for c in kids(p, "primitives") for g in kids(c, "gr_poly")]
                on_layers = (kids(p, "layers") or [[]])[0][1:]
                faces = "".join(s for s in "FB" if any(v in (s + ".Cu", "*.Cu", "F&B.Cu") for v in on_layers))
                pads.append((p[1], p[2], p[3], x, y, round((a - turn) % 360, 3), w, h, tuple((d + d)[:2]) if d else (), tuple(map(tuple, polys)), faces))
            out.append((fp[1].split(":")[-1], ref, kids(fp, "layer")[:1] == [["layer", "B.Cu"]], tuple(pads)))
    return out


def inside_poly(x, y, poly):
    odd = False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            odd = not odd
    return odd


def slot(x, y, w, h):
    """Is the point in a round hole or a slot of this size?"""
    r = min(w, h) / 2
    return math.hypot(max(0, abs(x) - (w / 2 - r)), max(0, abs(y) - (h / 2 - r))) <= r + 1e-6


def on(pad, x, y, hole):
    shape, px, py, a, w, h, drill, polys = pad[2:10]
    c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
    dx, dy = x - px, y - py
    dx, dy = dx * c - dy * s, dx * s + dy * c
    if hole:
        return bool(drill) and slot(dx, dy, *drill)
    if shape in ("circle", "oval"):
        return slot(dx, dy, w, h)
    return abs(dx) <= w / 2 + 1e-6 and abs(dy) <= h / 2 + 1e-6 or any(inside_poly(dx, dy, list(p)) for p in polys)


def shares(terminals, pads):
    """[(number, share of the terminal that lies on pads of its face, or for a pin in holes, of its own number)]"""
    out, n = [], 100
    for t in terminals:
        num, x, y, w, h = t[:5]
        pin, face = "pin" in t[5:], "B" if "B" in t[5:] else "F"
        mine = [p for p in pads if p[0] == num and (pin or face in p[10])]
        steps = [i / n - .5 for i in range(n + 1)] if pin else [(i + .5) / n - .5 for i in range(n)]      # a pin to its corners; a contact by area
        pts = [(x + w * u, y + h * v) for u in steps for v in steps]
        out.append((num + (" on the other face" if face == "B" else ""), sum(any(on(p, a, b, pin) for p in mine) for a, b in pts) / len(pts)))
    return out


def mirrored(pads, axis):
    return [(p[0], p[1], p[2], p[3] * (-1 if axis == "x" else 1), p[4] * (-1 if axis == "y" else 1), -p[5], p[6], p[7], p[8],
             tuple(tuple((u * (-1 if axis == "x" else 1), v * (-1 if axis == "y" else 1)) for u, v in q) for q in p[9]), p[10].translate({70: 66, 66: 70})) for p in pads]


def faults(row, pads, back):
    """What is wrong between the maker's terminals and these pads."""
    T = row["terminals"]
    bad = []
    lost = {p[0] for p in pads if p[0] and p[1] != "np_thru_hole"} ^ {t[0] for t in T if t[0]}
    if lost:
        bad.append("pads and terminals do not have the same numbers: " + ", ".join(sorted(lost)))
    need = lambda t: 0.999 if "pin" in t[5:] else row.get("min", SHARE)
    low = lambda P: [(num, k) for (num, k), t in zip(shares(T, P), T) if k < need(t)]
    # A part on the back is written mirrored, top to bottom by KiCad and left to right by some generators.
    got, P = min(((low(P), P) for P in ([mirrored(pads, "y"), mirrored(pads, "x")] if back else [pads])), key=lambda g: len(g[0]))
    if got:
        turned = low([(*p[:6], p[7], p[6], *p[8:]) for p in P])
        bad.append("on its pad lies only " + ", ".join("%.0f %% of terminal %s" % (100 * k, n) for n, k in got)
                   + ("; with every pad's width and height exchanged it would fit: the pads are TURNED BY 90 DEGREES" if not turned else ""))
    return bad


def reports(paths):
    """{footprint name, cut to 44 letters: [(was a land pattern laid on it, line)]} from footprint_check.py's output."""
    out = {}
    for p in paths:
        n = 0
        for line in open(p, encoding="utf-8"):
            m = re.match(r"\s*(ok|\?|!!)\s+(?:(C\d+)\s+)?(\S+)\s+(\S+)", line)
            if m:
                n += 1
                out.setdefault(m.group(3)[:44], []).append((bool(m.group(1) != "?" and m.group(2) and m.group(4) != "?"), " ".join(line.split())))
        if not n:
            raise ValueError("%s has no line that begins with ok, ? or !!: not a footprint_check.py report" % p)
    return out


def check(feet, table, rep, whole=True):
    """(errors, lines to print, [names with no witness])"""
    bad, say, none, used, seen = [], [], [], set(), {}
    kinds = {}
    for name, ref, back, pads in feet:
        kinds.setdefault((name, back, pads), []).append(ref)
    for key, row in table.items():
        sort = [k for k in ("terminals", "nothing_soldered", "excused") if k in row]
        if len(sort) != 1 or not row[sort[0]] or sort == ["terminals"] and not row.get("source"):
            bad.append('row "%s": needs one of terminals (with a source), nothing_soldered, excused' % key)
        elif any(set(t[5:]) - {"pin", "F", "B"} for t in row.get("terminals", [])):
            bad.append('row "%s": after the size only "pin", "F" or "B"' % key)
        elif "min" in row and not row.get("why"):
            bad.append('row "%s": a lower "min" needs a "why"' % key)
    count = dict.fromkeys(("maker's terminals", "JLCPCB's drawing", "nothing soldered", "excused", "no pads", "NOTHING"), 0)
    for (name, back, pads), refs in sorted(kinds.items(), key=lambda k: k[0][:2]):
        if not any(p[1] != "np_thru_hole" for p in pads):
            count["no pads"] += len(refs)
            continue
        who = "%s (%s%s)" % (name, ", ".join(sorted(refs)[:4]), ", ..." if len(refs) > 4 else "") if any(refs) else name
        keys = [k for k in table if k == name] or [k for k in table if fnmatch.fnmatchcase(name, k)]
        used.update(k for k in table if fnmatch.fnmatchcase(name, k) or k == name)
        lines = rep.get(name[:44], [])
        if keys:
            row = table[keys[0]]
            if row.get("terminals"):
                f = faults(row, pads, back)
                bad += ["%s: %s [%s]" % (who, x, row.get("source")) for x in f]
                count["maker's terminals"] += len(refs)
            else:
                kind = "nothing_soldered" if "nothing_soldered" in row else "excused"
                count[kind.replace("_", " ")] += len(refs)
                if kind == "excused" and name not in seen:
                    say.append("excused  %s: %s" % (who, row.get(kind)))
        elif any(v for v, _ in lines):
            if name not in seen:
                say += ["note     this code itself was not compared: " + s for v, s in lines if not v]
            count["JLCPCB's drawing"] += len(refs)
        else:
            count["NOTHING"] += len(refs)
            if name not in none:
                none.append(name)
                bad.append("%s: nothing has compared it with its part%s" % (who, "".join("\n        report: " + s for _, s in lines)))
        seen[name] = 1
    bad += ['row "%s" matches no footprint: renamed?' % k for k in table if whole and k not in used]
    if not sum(count.values()) - count["no pads"]:
        bad.append("no footprint with a pad was read: nothing was checked")
    say.insert(0, "%d footprints placed, compared by: " % len(feet) + ", ".join("%s %d" % kv for kv in count.items() if kv[1]))
    return bad, say, none


def self_test():
    """The Si549 as it was drawn on two boards in December 2026, and other planted faults. Each must be found by its own message."""
    b, l, x, y = 1.40, 1.17, 1.815, 3.025                                        # Skyworks 206617A, figure 6.1 and table 6.1
    term = [["1", -x, -2.54, l, b], ["2", -x, 0, l, b], ["3", -x, 2.54, l, b], ["4", x, 2.54, l, b], ["5", x, 0, l, b], ["6", x, -2.54, l, b],
            ["7", 0, -2.75, .60, 1.10], ["8", 0, 2.75, .60, 1.10]]
    at = [("1", -2.1, -2.54), ("2", -2.1, 0), ("3", -2.1, 2.54), ("4", 2.1, 2.54), ("5", 2.1, 0), ("6", 2.1, -2.54), ("7", 0, -y), ("8", 0, y)]

    def foot(name="Si549", six=(1.95, 1.55), two=(.75, 1.8), turn=0, back=False, move=0, extra="", ref="Y1"):
        pads = "".join('(pad "%s" smd rect (at %g %g %g) (size %g %g) (layers "%s.Cu"))' % (n, px + move, -py if back else py, turn, *(two if n in "78" else six), "B" if back else "F") for n, px, py in at)
        return '(footprint "lib:%s" (layer "%s.Cu") (at 10 20 %g) (property "Reference" "%s") %s%s)' % (name, "B" if back else "F", turn, ref, pads, extra)
    row = {"Si549": {"source": "206617A figure 6.1", "terminals": term}}
    pin = lambda drill: '(footprint "lib:Jack" (layer "F.Cu") (at 0 0) (property "Reference" "J1") (pad "1" thru_hole circle (at 0 0) (size 2 2) (drill %g)))' % drill
    jack = {"Jack": {"source": "drawing", "terminals": [["1", 0, 0, .8, .8, "pin"]]}}
    leg = lambda kept, back=False: '(footprint "lib:Edge" (layer "%s.Cu") (at 5 5) (property "Reference" "J2") %s)' % ("B" if back else "F", "".join(
        '(pad "2" smd rect (at 0 0) (size 1 4) (layers "%s.Cu" "%s.Mask"))' % (s, s) for s in kept))
    edge = {"Edge": {"source": "drawing", "terminals": [["2", 0, 0, .8, 3.8], ["2", 0, 0, .8, 3.8, "B"]]}}
    yes, no = "  ok C1     Si549      OSC-SMD_8P    2 placement(s)\n", "  ?         Si549      cannot fetch footprint for : HTTP Error 404: Not Found\n"
    cases = [                                                                      # what it is, file, table, report, words that must be in the errors ("" for none)
        ("right", foot(), row, {}, ""), ("right, turned on the board", foot(turn=90), row, {}, ""), ("right, on the back", foot(back=True, turn=270), row, {}, ""),
        ("pads turned", foot(six=(1.55, 1.95), two=(1.8, .75)), row, {}, "TURNED BY 90"), ("the same on the back", foot(six=(1.55, 1.95), two=(1.8, .75), back=True), row, {}, "TURNED BY 90"),
        ("moved by 0.6 mm", foot(move=.6), row, {}, "of terminal 7"), ("a pad too many", foot(extra='(pad "9" smd rect (at 0 0) (size 1 1) (layers "F.Cu"))'), row, {}, "same numbers: 9"),
        ("no witness", foot(), {}, {}, "nothing has compared it"), ("JLCPCB's drawing laid on it", foot(), {}, yes, ""), ("the same with a note", foot(), {}, yes.replace("ok", "!!"), ""),
        ("no drawing to lay on it", foot(), {}, no, "cannot fetch"), ("a code of which they have no drawing", foot(), {}, "  !! C2     Si549      ?     2 placement(s)\n", "nothing has compared it"),
        ("one code with a drawing, one without", foot(), {}, yes + no, ""), ("a drawing of another footprint", foot(), {}, yes.replace("Si549", "Si570"), "nothing has compared it"),
        ("nothing soldered", foot(), {"Si*": {"nothing_soldered": "test pads"}}, {}, ""),
        ("an empty reason", foot(), {"Si549": {"excused": ""}}, {}, "needs one of"), ("a lower limit without a reason", foot(), {"Si549": dict(row["Si549"], min=.5)}, {}, 'needs a "why"'),
        ("terminals without a source", foot(), {"Si549": {"terminals": term}}, {}, "with a source"),
        ("a row for a footprint that is gone", foot(), dict(row, Si570={"excused": "x"}), {}, "renamed?"), ("two of one name, one turned", foot() + foot(two=(1.8, .75), ref="Y2"), row, {}, "Y2"),
        ("a 0.8 mm square pin in a 1.2 mm hole", pin(1.2), jack, {}, ""), ("the same pin in a 1.0 mm hole", pin(1.0), jack, {}, "of terminal 1"), ("legs on both faces", leg("FB"), edge, {}, ""), ("the lower leg's pad is missing", leg("F"), edge, {}, "terminal 2 on the other face"), ("the upper leg's pad is missing", leg("B"), edge, {}, "0 % of terminal 2"),
        ("the same jack on the back, its far pad missing", leg("B", True), edge, {}, "terminal 2 on the other face"), ("a part whose pads are on the other face", foot().replace('"F.Cu"', '"B.Cu"').replace('(layer "B.Cu")', '(layer "F.Cu")'), row, {}, "0 % of terminal 1"),
        ("a word that means nothing", foot(), {"Si549": {"source": "x", "terminals": [t + ["Pin"] for t in term]}}, {}, 'only "pin"'),
        ("an empty board", "", {}, {}, "nothing was checked")]
    import tempfile
    wrong = 0
    with tempfile.TemporaryDirectory() as d:
        for what, text, table, rep, want in cases:
            f = os.path.join(d, "t.kicad_pcb")
            open(f, "w", encoding="utf-8").write("(kicad_pcb %s)" % text)
            g = os.path.join(d, "report.txt")
            open(g, "w", encoding="utf-8").write(rep or "")
            bad = check(read(f), table, reports([g] if rep else []))[0]
            good = not bad if not want else len(bad) == 1 and want in bad[0]
            wrong += not good
            print("%-4s %s%s" % ("ok" if good else "FAIL", what, "" if good else ": " + repr(bad)))
    print("%d cases, %d wrong" % (len(cases), wrong))
    return 1 if wrong else 0


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("path", nargs="?"), a.add_argument("table", nargs="?"), a.add_argument("--report", action="append", default=[])
    a.add_argument("--todo", action="store_true"), a.add_argument("--self-test", action="store_true")
    a = a.parse_args()
    if a.self_test:
        return self_test()
    if not a.path or not a.table:
        sys.exit("give a board or a library, and the table (an empty one is {})")
    table = json.load(open(a.table, encoding="utf-8")) if os.path.exists(a.table) or not a.todo else {}
    bad, say, none = check(read(a.path), table, reports(a.report), not a.path.endswith(".kicad_mod"))
    if a.todo:
        print(json.dumps({n: {"source": "", "terminals": []} for n in none}, indent=1))
        return 0
    print("\n".join(say + ["FAIL  " + b for b in bad] + ["%d faults" % len(bad)]))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
