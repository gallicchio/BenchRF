#!/usr/bin/env python3
"""The pictures of README.md and the schematic's PDF, made from the files as they are.

    python3 tools/readme_figures.py             all of them (some six minutes)
    python3 tools/readme_figures.py sch         the schematic's alone: its PDF, page 1, one board port (seconds)
    python3 tools/readme_figures.py render      the board's and the case's alone: tools/render_board.py, which can also do one view, small, in half a minute

Needs Pillow and numpy ($BENCHRF_EM's Python, or the environment "em"), and what tools/render_board.py says. Writes docs/BenchRF_schematic.pdf and docs/images/.
"""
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

EM = os.environ.get("BENCHRF_EM") or os.path.expanduser("~/.local/micromamba/envs/em/bin/python")
OUT, WORK = os.path.join(ROOT, "docs", "images"), os.path.join(ROOT, "build", "figures")
PDF = os.path.join(ROOT, "docs", BI.NAME + "_schematic.pdf")
PORT = ("ports_1_2", (12.6, 37, 301, 166.5))                 # the sheet, and the window on it in mm: board port 1


def schematic():
    kienv.run_cli(["sch", "export", "pdf", "-o", PDF, os.path.join(BI.HW, BI.NAME + ".kicad_sch")])
    raw = open(PDF, "rb").read()                          # the time of plotting: the day of the revision, so that the same sheets give the same file
    stamp = BI.DATE.replace("-", "").encode()
    raw = re.sub(rb"(/(?:Creation|Mod)Date ?\(D:)(\d{14})", lambda m: m.group(1) + stamp + b"000000", raw)
    open(PDF, "wb").write(raw)
    names = re.findall(r'"Sheetfile" "(\w+)\.kicad_sch"', open(os.path.join(BI.HW, BI.NAME + ".kicad_sch")).read())
    pages = dict(re.findall(r'"Sheetfile" "(\w+)\.kicad_sch".*?\(page "(\d+)"\)', open(os.path.join(BI.HW, BI.NAME + ".kicad_sch")).read(), re.S))
    assert len(pages) == len(names)
    x0, y0, x1, y1 = PORT[1]
    for name, page, dpi, box in (("schematic", 1, 400, None), ("schematic_port", int(pages[PORT[0]]), 450, (x0, y0, x1, y1))):
        cmd = ["pdftoppm", "-r", str(dpi), "-f", str(page), "-l", str(page), "-png", "-singlefile"]
        if box:
            k = dpi / 25.4
            cmd += ["-x", str(int(box[0] * k)), "-y", str(int(box[1] * k)), "-W", str(int((box[2] - box[0]) * k)), "-H", str(int((box[3] - box[1]) * k))]
        subprocess.check_call(cmd + [PDF, os.path.join(WORK, name)])
        shrink(name, 2200)                                # plotted fine and scaled down: at this size directly, thin and bold lines come out alike
    return "%d pages" % (len(pages) + 1)


def shrink(name, width):
    """The picture at the width asked for, with 256 colours: a tenth of the bytes, nothing to see of it."""
    subprocess.check_call([EM, "-c", """
import sys
from PIL import Image
src, dst, width = sys.argv[1], sys.argv[2], int(sys.argv[3])
im = Image.open(src).convert("RGBA")
white = Image.new("RGBA", im.size, (255, 255, 255, 255)); white.alpha_composite(im); im = white.convert("RGB")
if width and im.width > width:
    im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
im.quantize(256, dither=Image.Dither.NONE).save(dst, optimize=True)
""", os.path.join(WORK, name + ".png"), os.path.join(OUT, name + ".png"), str(width or 0)])


def main(what):
    os.makedirs(WORK, exist_ok=True)
    os.makedirs(OUT, exist_ok=True)
    what = what or ["sch", "render"]
    if "sch" in what:
        print("schematic: %s, docs/%s" % (schematic(), os.path.basename(PDF)))
    if "render" in what:
        subprocess.check_call([sys.executable, os.path.join(HERE, "render_board.py")])
    for f in sorted(os.listdir(OUT)):
        print("  docs/images/%-20s %4d kB" % (f, os.path.getsize(os.path.join(OUT, f)) // 1024))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
