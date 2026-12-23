#!/usr/bin/env python3
"""The findings of the last tools/pcb_check.py run, with their places in board coordinates (gen/rfplan.py's frame).

    python3 tools/drc_show.py [-x type,type]      all kinds but the ones named; at most 14 of each
"""
import collections
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
skip = sys.argv[2].split(",") if "-x" in sys.argv else []
d = json.load(open(os.path.join(ROOT, "hardware", "checks", "drc.json")))
seen = collections.Counter()
for g in ("violations", "unconnected_items", "schematic_parity"):
    for v in d.get(g, []):
        if v["type"] in skip:
            continue
        seen[v["type"]] += 1
        if seen[v["type"]] <= 14:
            print("%s %s | %s | %s" % (v["severity"][:4], v["type"], v["description"][:125], "; ".join(
                "%s (%.2f,%.2f)" % (i["description"][:62], i["pos"]["x"] - 150, i["pos"]["y"] - 60) for i in v["items"][:2])))
