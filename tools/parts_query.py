#!/usr/bin/env python3
"""Print what JLCPCB lists for a few keywords: code, part number, package, stock, price at 10, library, description.

    python3 tools/parts_query.py "PE43711" "AD8317"
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jlc_api as J                                                     # noqa: E402

for kw in sys.argv[1:]:
    print("==", kw)
    rows = J.search(kw, page_size=12)
    rows = rows[0] if isinstance(rows, tuple) else rows
    for p in rows[:12]:
        price = J.unit_price(p, 10)
        print("  %-10s %-30s %-22s stock %-7s $%-7s %-7s %s" % (
            p.get("componentCode"), (p.get("componentModelEn") or "")[:30], (p.get("componentSpecificationEn") or "")[:22],
            p.get("stockCount"), price, p.get("componentLibraryType"), (p.get("describe") or "")[:140]))
