#!/usr/bin/env python3
"""What the queue (run.py) has still to solve: each window of the plan's own parts with port runs left, how many, and of how many. The
single-purpose windows (board..., island..., pair..., whole...) are not looked at. Nothing printed: all of it is solved.

    ~/.local/micromamba/envs/em/bin/python sim/field/left.py
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import windows as W                                                     # noqa: E402

for name in W.rects():
    if re.match("board|island|pair|whole", name):
        continue
    w = W.window(name)
    left = [k for k in w.drive if not os.path.exists(w.file(k))]
    if left:
        print(name, len(left), len(w.drive))
