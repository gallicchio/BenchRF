#!/usr/bin/env python3
"""Do any two words of the schematic's PDF overlap? The PDF is what is read, so it is what is checked.

    python3 tools/sch_text_check.py [schematic.kicad_sch]      default: the board's root sheet

From CostasLink-FMC's tool of the same name. KiCad plots the schematic to build/sch_text/<name>.pdf; pdftotext -bbox
gives each word's box, page by page. A word box holds far more than the glyphs (about 2.6 times the font's size), so two
words on neighbouring lines of one note overlap as boxes: two words count as overlapping when their boxes' centres are
less than 0.42 of a box apart vertically (their glyphs then meet) and the boxes overlap by more than a fifth of the
narrower one's width. Pin numbers and names are words like any other. Exit 1 if any overlap is found.
"""
import collections
import html
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "gen"))
import kienv                                                            # noqa: E402
import board_info as BI                                                 # noqa: E402


def words(pdf):
    """[(page number, [(x0, y0, x1, y1, word)])] in points."""
    out = subprocess.run(["pdftotext", "-bbox", pdf, "-"], capture_output=True, text=True, check=True).stdout
    pages = []
    for m in re.finditer(r'<page width="[\d.]+" height="[\d.]+">(.*?)</page>', out, re.S):
        pages.append((len(pages) + 1, [(float(a), float(b), float(c), float(d), html.unescape(w)) for a, b, c, d, w in re.findall(
            r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</word>', m.group(1))]))
    return pages


def check(sch):
    """(how many words, [a line for each overlapping pair])."""
    out_dir = os.path.join(ROOT, "build", "sch_text")
    os.makedirs(out_dir, exist_ok=True)
    pdf = os.path.join(out_dir, os.path.splitext(os.path.basename(sch))[0] + ".pdf")
    kienv.run_cli(["sch", "export", "pdf", "-o", pdf, sch])
    bad, n = [], 0
    for page, ws in words(pdf):
        n += len(ws)
        cells = collections.defaultdict(list)            # 20 pt cells: each word is tested against its neighbours only
        for i, (x0, y0, x1, y1, w) in enumerate(ws):
            for cx in range(int(x0 // 20), int(x1 // 20) + 1):
                for cy in range(int(y0 // 20), int(y1 // 20) + 1):
                    cells[(cx, cy)].append(i)
        for i, j in sorted({(i, j) for idx in cells.values() for i in idx for j in idx if i < j}):
            p, q = ws[i], ws[j]
            ox, oy = min(p[2], q[2]) - max(p[0], q[0]), min(p[3], q[3]) - max(p[1], q[1])
            if ox <= 0 or oy <= 0:
                continue
            hmin, wmin = min(p[3] - p[1], q[3] - q[1]), min(p[2] - p[0], q[2] - q[0])
            if abs((p[1] + p[3]) - (q[1] + q[3])) / 2 < 0.42 * hmin and ox > 0.2 * wmin:
                bad.append("page %d: %r on %r at (%.0f, %.0f) mm" % (page, p[4], q[4], p[0] * 25.4 / 72, p[1] * 25.4 / 72))
    if not n:
        raise SystemExit("sch_text_check: no words on %s: nothing was checked" % os.path.basename(pdf))
    return n, bad


if __name__ == "__main__":
    n, bad = check(os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else BI.SCH)
    for m in bad:
        print("  " + m)
    print("sch_text_check: %d words on the PDF's pages, %d overlapping pairs" % (n, len(bad)))
    sys.exit(1 if bad else 0)
