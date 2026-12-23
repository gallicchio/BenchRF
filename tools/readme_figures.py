#!/usr/bin/env python3
"""The pictures of README.md and the schematic's PDF, made from the files as they are.

    python3 tools/readme_figures.py             all of them (about a minute)
    python3 tools/readme_figures.py sch         the schematic's alone: its PDF, page 1, one board port
    python3 tools/readme_figures.py render      the board's alone: KiCad's 3D view from a corner, the top, the bottom
    python3 tools/readme_figures.py case        the printed case with the board in it (OpenSCAD's shapes, drawn by mech/view.py)

Needs Pillow and numpy ($BENCHRF_EM's Python, or the environment "em"). Writes docs/BenchRF_schematic.pdf and docs/images/*.png.
"""
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "gen"))
import kienv                                                            # noqa: E402
import board_info as BI                                                 # noqa: E402

EM = os.environ.get("BENCHRF_EM") or os.path.expanduser("~/.local/micromamba/envs/em/bin/python")
OUT, WORK = os.path.join(ROOT, "docs", "images"), os.path.join(ROOT, "build", "figures")
PDF = os.path.join(ROOT, "docs", BI.NAME + "_schematic.pdf")
# name -> the view's options, and the width of the picture in pixels
RENDERS = {
    "board_iso": (["--side", "top", "--rotate", "-48,0,28", "--perspective", "--zoom", "1.0", "-w", "3000", "-h", "1900"], 1800),
    "board_top": (["--side", "top", "--zoom", "1.6", "-w", "2600", "-h", "1300"], 1800),
    "board_bottom": (["--side", "bottom", "--zoom", "1.6", "-w", "2600", "-h", "1300"], 1800),
}
PORT = ("ports_1_2", (13, 27, 296, 149))                 # the sheet, and the window on it in mm: board port 1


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


def shrink(name, width, crop=False):
    """The picture cut to what is on it, at the width asked for, with 256 colours: a tenth of the bytes, nothing to see of it."""
    subprocess.check_call([EM, "-c", """
import sys
from PIL import Image, ImageChops
src, dst, width, crop = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4] == "1"
im = Image.open(src).convert("RGBA")
white = Image.new("RGBA", im.size, (255, 255, 255, 255)); white.alpha_composite(im); im = white.convert("RGB")
if crop:
    b = ImageChops.difference(im, Image.new("RGB", im.size, im.getpixel((2, 2)))).point(lambda v: 255 if v > 12 else 0).getbbox()
    m = 14
    im = im.crop((max(0, b[0] - m), max(0, b[1] - m), min(im.width, b[2] + m), min(im.height, b[3] + m)))
if width and im.width > width:
    im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
im.quantize(256, dither=Image.Dither.FLOYDSTEINBERG if crop else Image.Dither.NONE).save(dst, optimize=True)
""", os.path.join(WORK, name + ".png"), os.path.join(OUT, name + ".png"), str(width or 0), "1" if crop else "0"])


def render(name):
    args, width = RENDERS[name]
    kienv.run_cli(["pcb", "render", "--quality", "high", "--background", "transparent", "-o", os.path.join(WORK, name + ".png")] + args + [BI.PCB])
    shrink(name, width, crop=True)
    return name


def main(what):
    os.makedirs(WORK, exist_ok=True)
    os.makedirs(OUT, exist_ok=True)
    what = what or ["sch", "render", "case"]
    if "sch" in what:
        print("schematic: %s, docs/%s" % (schematic(), os.path.basename(PDF)))
    if "render" in what:
        with ThreadPoolExecutor(3) as pool:
            print("renders: " + ", ".join(pool.map(render, RENDERS)))
    if "case" in what:
        subprocess.check_call([EM, os.path.join(ROOT, "mech", "view.py"), os.path.join(WORK, "case.png")])
        shrink("case", 1600, crop=True)
        print("case")
    for f in sorted(os.listdir(OUT)):
        print("  docs/images/%-20s %4d kB" % (f, os.path.getsize(os.path.join(OUT, f)) // 1024))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
