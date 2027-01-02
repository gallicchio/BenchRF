# JLCPCB's production file for BenchRF rev A: checked 2027-01-01, NOT to be confirmed

The file is `BenchRF_gerbers_Y34.zip`, kept in `mfg/production_2027-01-01/` on this disk only. Checked with `python3 tools/production_file.py <zip>`, which
compares every layer, hole and line of JLCPCB's artwork with what was uploaded and holds its copper against the circuit. Nothing here is measured on a board.

**Rejected by Jason on 2027-01-01 with the note below; the corrected file has not come yet.**

**Verdict: ask for a corrected file.** The rails are on the wrong edges, and because of them the jacks' centre pads were cut short.

## To be corrected

| What | In JLCPCB's file | Ordered |
|---|---|---|
| Rails | 5 mm on both **long** edges, joined by V-cuts along all 200 mm; none on the short edges; panel 200 x 84 mm | on the two **short** edges only, with a routed gap and tabs (`ASSEMBLY_REQUEST.txt` and `.png` in the zip, and the Assembly remark) |
| Centre pads of the 22 RF jacks, top side: J1 to J8, J11 to J14, J21 to J28, J31, J32 | end 0.40 mm before the board's edge | run to the edge; "trim 0.2 mm at most" (the PCB remark, which their record repeats) |
| Ground and supply copper along the long edges, every layer but In3 | ends 0.40 mm from the edge | 0.30 mm: a consequence of the V-cut, to be put back with it |

Why it matters: the jacks' flanges must stand flat on a clean edge (`JACKS_BY_HAND.txt`), and a V-cut leaves a rough one. A gap there costs match at 6 GHz. Ceramic
capacitors stand 1.74 mm and the jacks' lights 1.60 mm from the cut, where breaking off a rail bends the board. How much it would cost was not computed.

**Why it happened, as far as their record shows:** it holds the PCB remark in Chinese, complete, and nothing of the Assembly remark, which is where the rails were written. It says that
two rails of 0.50 cm were added "in the 7.40 cm direction" and suggests the side that does not disturb the soldering.

## The message to JLCPCB

Their box takes about 500 characters and one zip file. The note, 436 characters:

> Do NOT produce this file. Rails and V-cuts are on the 2 LONG edges: wrong, SMA edge jacks go there. Remove them. Put rails on the 2 SHORT edges only, with a routed gap and tabs, no V-cut. Restore the copper at the long edges as in our Gerbers: 22 SMA pads were cut back 0.40 mm, 0.2 mm at most is allowed. Change nothing else. See CORRECTION.txt and CORRECTION.png in the zip; its Gerbers are unchanged. Then send a new file to confirm.

The zip is `mfg/production_2027-01-01/BenchRF_correction.zip`: the 21 uploaded files, byte for byte, in case an upload there replaces the order's, with `CORRECTION.txt`
(the places for tabs; English and Chinese) and `CORRECTION.png` (wrong and right, one above the other).

## What is right

- **The upload arrived whole:** all 21 files, byte for byte.
- **The order:** 6 layers, 1 oz outside and 0.5 oz inside, TG155, green, white, ENIG, holes filled with resin. The stack-up adds up to 1.5544 mm, as JLC06161H-7628 does.
- **Impedance:** their calculation gives 50 ohm for our 0.32 mm line with its 0.25 mm gap, and proposes no change.
- **Nets:** all 410 hang together in their copper, and no two are joined.
- **Holes:** every one is there at its size, none is new on the board, and all 3,617 small ones are on the list to be filled, the 252 in the QFN-24s' centre pads among them.
- **Mask and ink:** no opening bares another net's copper; the least web between two openings is 0.125 mm. The printing is the same but for slivers beside openings.

## What JLCPCB changed as usual

- **The outer copper is drawn larger, for etching to take back:** tracks by 0.025 mm, the 0.32 mm lines to 0.358 mm, and the gap beside them from 0.25 to 0.22 mm. That this is the etching allowance is our reading; their record keeps 0.32 mm as the finished width.
- **Found on a second look, 18:45** (the first one passed over rings thinner than about 0.06 mm; the raconAntenna session found that gap in the tool):
  - The copper rings round the vias are larger: from 0.45 to 0.506 mm outside and 0.554 mm inside, in the artwork. Between two nets at least 0.106 mm is left after etching
    (JLCPCB makes 0.09). The RF lines' 70 vias have no rings inside, and outside they end up about 0.015 mm larger a side: too little to matter at 6 GHz, by estimate.
  - The mask openings of the 28 QFN-24s' 672 pads and of D41's and D42's are tighter: 0.013 mm beyond the pad on each side, where 0.03 and 0.05 mm were drawn. They still leave the whole pad open.
  - Three short supply or control tracks beside such rings are moved by about 0.05 mm.
- 265 rings on In3 (the supply layer) are gone at holes that nothing on that layer hangs on.
- The USB socket's slots and the unplated holes are drilled 0.05 to 0.15 mm larger.
- J41's and J42's pads on the left edge are trimmed by 0.20 mm, which the remark allows.

The next file goes through the same check. If JLCPCB refuses rails on the short edges, decide anew before confirming.
