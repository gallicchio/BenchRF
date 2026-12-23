#!/usr/bin/env python3
"""The board's layers as pictures, cropped to the board: build/pdf/<layer>.png, 300 dots an inch.

    python3 tools/plot_layers.py [x0 y0 x1 y1 [dpi]]        board coordinates (gen/rfplan.py's frame), for a closer look
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "gen"))
import board_info as BI                                                 # noqa: E402
import kienv                                                            # noqa: E402

LAYERS = {"f": "F.Cu,F.Mask,Edge.Cuts", "in1": "In1.Cu,Edge.Cuts", "in2": "In2.Cu,Edge.Cuts", "in3": "In3.Cu,Edge.Cuts", "in4": "In4.Cu,Edge.Cuts",
          "b": "B.Cu,Edge.Cuts", "silk": "F.Mask,F.Silkscreen,Edge.Cuts", "bsilk": "B.Mask,B.Silkscreen,Edge.Cuts"}


def main():
    from PIL import Image
    a = [float(v) for v in sys.argv[1:]]
    x0, y0, x1, y1 = a[:4] if len(a) >= 4 else (-101, -1, 101, 75)
    dpi = int(a[4]) if len(a) > 4 else 300
    out = os.path.join(ROOT, "build", "pdf")
    os.makedirs(out, exist_ok=True)
    for n, layers in LAYERS.items():
        pdf = os.path.join(out, n + ".pdf")
        if not os.path.exists(pdf) or os.path.getmtime(pdf) < os.path.getmtime(BI.PCB):
            kienv.run_cli(["pcb", "export", "pdf", "--layers", layers, "--mode-single", "-o", pdf, BI.PCB])
        k = dpi / 25.4
        subprocess.run(["pdftoppm", "-r", str(dpi), "-png", "-singlefile", "-x", str(int((150 + x0) * k)), "-y", str(int((60 + y0) * k)),
                        "-W", str(int((x1 - x0) * k)), "-H", str(int((y1 - y0) * k)), pdf, os.path.join(out, n)], check=True, timeout=120)
        print(n, Image.open(os.path.join(out, n + ".png")).size)


main()
