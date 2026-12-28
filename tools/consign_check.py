#!/usr/bin/env python3
"""Would any part of this board have to be sent in to JLCPCB (consigned)? Asks its parts library now, for the design as it is now. ~/pcbs/CONSIGNMENT.md points here.

    python3 tools/consign_check.py                        for the 3 boards that are assembled
    python3 tools/consign_check.py 5                      for 5 boards
    python3 tools/consign_check.py --check PE42482        one part, by JLCPCB's code or the maker's number: on the board? does JLCPCB have enough?
    python3 tools/consign_check.py --jacks-at-jlcpcb      as if JLCPCB were to fit the SMA jacks too
    python3 tools/consign_check.py --lab                  what Jason buys and has sent to the lab: ~/pcbs/BUY_FOR_LAB.md points here. Asks nobody. Exit 3: still to buy, 0: nothing

The last line is the answer. Exit 0: nothing to consign (with --check: NOT NEEDED). 3: something is short (STILL NEEDED). 2: it could not ask, so nothing is known.
The parts come from the netlist and the board file. "Free" is the smaller of the stock and what other orders leave of it; "to buy" has JLCPCB's own spares in it.
It changes nothing in the design and takes some 10 seconds. That it can say "short": ask it for 100 boards.

What no file can know is written here by hand. Whoever learns of it, change it here and in ~/pcbs/CONSIGNMENT.md:"""
ORDERED = None              # "2027-01-05": PAID, then nothing is needed any more
# Submitted is not ordered: no part is known to be held until it is paid, so the stock still counts. mfg/make_release.py leaves the uploaded files alone while either is set.
SUBMITTED = "2026-12-28, 03:09, not paid: it waits for the finance office (~/pcbs/raconDigitalPCB/hardware/mfg/AWAITING_PAYMENT.md)"
JACKS_BY_HAND = True        # Jason buys the 24 SMA jacks a board and solders them himself (his words of 2026-12-24); JLCPCB leaves them off
LAB_BOUGHT = 0              # the jacks bought so far for this board, spares too: then change the Status in ~/pcbs/BUY_FOR_LAB.md as well
CRYSTALS = ""               # "5, 2027-01-02": the ABM8-272-T3 in reserve for Y1
SENT = {}                   # {JLCPCB's code: "40 pieces, 2027-01-02"}: applied for, bought or sent in

import argparse, collections, os, re, sys                                # noqa: E401,E402
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "tools"), os.path.join(ROOT, "gen")]
import board_info as BI                                                 # noqa: E402
import jlc_api                                                          # noqa: E402
from sexp import parse, kids, kid, val                                  # noqa: E402
JACK = "SMA_EndLaunch"
SPARE_JACKS = 4             # as in JACKS_BY_HAND.txt (mfg/order_form.py)


def fitted():
    """({JLCPCB's code: [references]}, {the jacks' code: [references]}, [references without a code]) of what stands on the board."""
    code = {}
    for c in kids(kid(parse(open(BI.NETLIST, encoding="utf-8").read())[0], "components"), "comp"):
        for f in kids(kid(c, "fields") or [], "field"):
            if val(kid(f, "name")) == "LCSC" and len(f) > 2:
                code[val(kid(c, "ref"))] = val(f, 2)
    parts, jacks, none = collections.defaultdict(list), collections.defaultdict(list), []
    for f in kids(parse(open(BI.PCB, encoding="utf-8").read())[0], "footprint"):
        ref = next(val(p, 2) for p in kids(f, "property") if val(p, 1) == "Reference")
        if re.fullmatch(r"(TP|H|FID)\d+", ref):                         # bare pads, holes and the camera's marks
            continue
        if not code.get(ref):
            none.append(ref)
        else:
            (jacks if JACK in val(f, 1) else parts)[code[ref]].append(ref)
    return parts, jacks, none


def main():
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("boards", nargs="?", type=int, default=3)
    a.add_argument("--check", metavar="PART")
    a.add_argument("--jacks-at-jlcpcb", action="store_true")
    a.add_argument("--lab", action="store_true")
    o = a.parse_args()
    parts, jacks, none = fitted()
    by_hand = JACKS_BY_HAND and not o.jacks_at_jlcpcb
    if len(parts) < 40 or sum(map(len, jacks.values())) != 24:
        print("%d codes and %d jacks read from the design: this script no longer understands it" % (len(parts), sum(map(len, jacks.values()))))
        return 2
    if o.lab:
        need = 24 * o.boards if by_hand else 0
        left = need + SPARE_JACKS - LAB_BOUGHT if need else 0
        print("Amphenol RF 132322, SMA edge jack: 24 on the board, %d for %d boards, %d with spares, %d bought" % (need, o.boards, need + SPARE_JACKS if need else 0, LAB_BOUGHT))
        print("In case a board does not start (docs/REV_A_RISK.md): 5 of Abracon ABM8-272-T3, the 12 MHz crystal that belongs at Y1. %s" % (CRYSTALS or "Not bought"))
        print("STILL TO BUY: %d" % left if left > 0 else "NOTHING TO BUY")
        return 3 if left > 0 else 0
    every = {c: sorted(r, key=lambda x: (re.sub(r"\d", "", x), int(re.sub(r"\D", "", x)))) for c, r in {**parts, **jacks}.items()}
    try:
        jlc_api.fresh(every, hours=0)
        got = {c: jlc_api.by_code(c) for c in every}
    except Exception as e:                                              # noqa: BLE001
        print("could not ask JLCPCB: %r. Nothing is known" % e)
        return 2
    rows = []
    for c, refs in every.items():
        p, when = got[c]
        p = p or {}
        free = min(int(p.get("stockCount") or 0), int(p["canPresaleNumber"]) if p.get("canPresaleNumber") is not None else 10 ** 9)
        need = jlc_api.order_qty(p, len(refs) * o.boards)
        rows.append((free / need, c, p.get("componentModelEn") or "not listed", refs, free, need, when[:16].replace("T", " ")))
    rows.sort()
    home = set(jacks) if by_hand else set()
    if o.check:
        want = o.check.upper()
        rows = [r for r in rows if r[1] == want or r[2].upper().startswith(want)]
        if not rows:
            print("NOT NEEDED: %s is not on this board" % o.check)
            return 0
    short = [r for r in rows if r[0] < 1 and r[1] not in home]
    for q, c, name, refs, free, need, when in rows if o.check else short + [r for r in rows if r[1] not in home and r not in short][:6]:
        print("%-10s %-24s %2d a board, %4d to buy, %7d free at %s: %-22s %s" % (
            c, name[:24], len(refs), need, free, when, "not for JLCPCB" if c in home else "SHORT" if q < 1 else "thin" if q < 4 else "enough",
            ",".join(refs[:4]) + ("..." if len(refs) > 4 else "")) + ("   SENT: " + SENT[c] if c in SENT else ""))
    if none:
        print("on the board, but without a JLCPCB code: " + ", ".join(none))
    if home and not o.check:
        print("Not for JLCPCB: %d SMA jacks, Amphenol RF 132322, for %d boards, and a few spare. Jason buys and solders them." % (24 * o.boards, o.boards))
    if ORDERED:
        print("NOTHING TO CONSIGN: the board was ordered, %s" % ORDERED)
        return 0
    if SUBMITTED:
        print("Submitted to JLCPCB %s" % SUBMITTED)
    if o.check:
        r = rows[0]
        print("STILL NEEDED for %d boards" % o.boards if short else "NOT NEEDED for %d boards: %s" % (
            o.boards, "Jason solders it himself" if r[1] in home else "JLCPCB has enough"))
    elif short or none:
        print("%d TO CONSIGN OR REPLACE for %d boards: %s" % (len(short) + len(none), o.boards, ", ".join([r[1] for r in short] + none)))
    else:
        print("NOTHING TO CONSIGN: %d codes asked, for %d boards" % (len(rows) - len(home), o.boards))
    return 3 if short or none else 0


if __name__ == "__main__":
    sys.exit(main())
