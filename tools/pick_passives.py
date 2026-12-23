#!/usr/bin/env python3
"""Choose a JLCPCB code for each odd-value passive: the best-stocked row that is exactly the value, size and grade asked.

    python3 tools/pick_passives.py      -> gen/passive_codes.json
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import jlc_api as J                                                     # noqa: E402

WANT = {  # key: (search words, words the description must hold)
    "R|16R5|0402": ("16.5Ω 0402 1%", ["16.5Ω", "±1%"]), "R|82R5|0402": ("82.5Ω 0402 1%", ["82.5Ω", "±1%"]),
    "R|93R1|0402": ("93.1Ω 0402 1%", ["93.1Ω", "±1%"]), "R|52R3|0402": ("52.3Ω 0402 1%", ["52.3Ω", "±1%"]),
    "R|510R|0402": ("510Ω 0402 1%", ["510Ω", "±1%"]), "R|820R|0402": ("820Ω 0402 1%", ["820Ω", "±1%"]),
    "R|2k|0402": ("2kΩ 0402 1%", ["2kΩ", "±1%"]),
    "C|47n|0402": ("47nF 0402 X7R", ["47nF", "X7R"]), "C|330p|0402": ("0402CG331J500NT", ["330pF"]),
    "C|6n8|0402": ("6.8nF 0402 X7R", ["6.8nF", "X7R"]), "C|150p|0402": ("0402CG151J500NT", ["150pF"]),
    "C|1n|0402": ("CL05B102KB5NNNC", ["1nF", "X7R"]),
}
out = {}
for key, (kw, must) in WANT.items():
    rows = J.search(kw, page_size=60)
    rows = rows[0] if isinstance(rows, tuple) else rows
    good = []
    for p in rows:
        d = p.get("describe") or ""
        if (p.get("componentSpecificationEn") or "") != "0402":
            continue
        if all(re.search(r"(?<![\d.])" + re.escape(m), d) if m[0].isdigit() else m in d for m in must):
            good.append(((p.get("componentLibraryType") == "base"), p.get("stockCount") or 0, p))
    good.sort(key=lambda g: (g[0], g[1]), reverse=True)
    if not good:
        print("NOTHING for", key)
        continue
    base, stock, p = good[0]
    out[key] = [p["componentCode"], p["componentModelEn"]]
    print("%-14s %-10s %-22s stock %-9d %-6s %s" % (key, p["componentCode"], p["componentModelEn"], stock,
                                                   p["componentLibraryType"], (p.get("describe") or "")[:70]))
json.dump(out, open(os.path.join(ROOT, "gen", "passive_codes.json"), "w"), indent=1, sort_keys=True)
