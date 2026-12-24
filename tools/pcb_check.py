#!/usr/bin/env python3
"""KiCad's own checks of the finished board: design rules, unconnected items, and parity with the schematic.

    python3 tools/pcb_check.py [-v]      writes hardware/checks/drc.json; exits 1 on any error or unconnected item
    python3 tools/pcb_check.py --planned [-v]    after gen/board.py --planned: the same, but what waits for the router is no fault

-v prints every finding with its place in board coordinates (gen/rfplan.py's frame), the rest one line a kind.
"""
import collections
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "gen"))
import board_info as BI                                                 # noqa: E402
import kienv                                                            # noqa: E402

ORIGIN = (150.0, 60.0)                                  # gen/board.py


def main():
    planned = "--planned" in sys.argv
    out = os.path.join(ROOT, "build", "drc_planned.json") if planned else os.path.join(BI.CHECKS, "drc.json")
    os.makedirs(BI.CHECKS, exist_ok=True)
    kienv.run_cli(["pcb", "drc", "--format", "json", "--severity-all", "--schematic-parity", "--units", "mm", "-o", out, BI.PCB], ok=(0, 5))
    d = json.load(open(out))
    if planned:
        d["unconnected_items"] = []
        d["violations"] = [v for v in d["violations"] if v["type"] not in ("via_dangling", "track_dangling")]
    n = collections.Counter()
    for group, items in (("", d["violations"]), ("unconnected ", d["unconnected_items"]), ("parity ", d.get("schematic_parity", []))):
        for v in items:
            n[(v["severity"], group + v["type"])] += 1
            if "-v" in sys.argv:
                at = "; ".join("%s (%.2f, %.2f)" % (i["description"][:70], i["pos"]["x"] - ORIGIN[0], i["pos"]["y"] - ORIGIN[1]) for i in v["items"][:2])
                print("%-7s %-26s %s | %s" % (v["severity"], group + v["type"], v["description"][:90], at))
    for (sev, t), k in sorted(n.items()):
        print("%5d  %-8s %s" % (k, sev, t))
    bad = sum(k for (sev, t), k in n.items() if sev == "error")
    print("DRC: %d errors, %d warnings, %d unconnected" % (bad, sum(n.values()) - bad, len(d["unconnected_items"])))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
