#!/usr/bin/env python3
"""How a KiCad placement becomes a JLCPCB CPL rotation.  THE SOURCE OF TRUTH.

Import this; do not re-derive it.  It is the accumulated result of reading
JLCPCB's "Confirm parts placement" preview on real uploads, and every number
in it cost somebody a look at a screenshot.

    from jlc_rotation import cpl_rotation
    rot = cpl_rotation(native_degrees, side, footprint_name, lcsc_code)

TWO INDEPENDENT THINGS, APPLIED IN THIS ORDER:

  1. the bottom-side mirror, a property of how JLCPCB reads the BOARD;
  2. a correction, a property of JLCPCB's PARTS LIBRARY: per part
     (JLC_ROTATION_BY_PART, by LCSC code) where there is one, else per
     footprint (JLC_ROTATION).

Order matters and is not arbitrary -- see BOTTOM_FLIP.  Getting it backwards
moves parts that are known good.

(Copied into GPiBridge from the ECP5-2ADC-2DAC and Icepi Zero boards, where
every reading in JLC_ROTATION was made.  GPiBridge's corrections are in
JLC_ROTATION_BY_PART: predicted from JLCPCB's own drawings, then read in the
preview of GPiBridge rev A on 2026-10-06, all eleven right.)

ROTATION IS NOT THE WHOLE STORY: POSITION TOO.  JLCPCB puts THEIR library
part's origin where the CPL says.  Where their origin is not KiCad's, the
part lands off its pads by the difference, whatever the rotation.  Every
USB-C so far has: 1.3-1.6 mm towards its pad row, so the preview showed it
hanging off the board until Jason moved it by hand.  mfg/footprint_check.py
measures that offset for every part from their land pattern (its "datum"),
and mfg/make_release.py moves the JLCPCB CPL by it.
"""

import sys


# ---------------------------------------------------------------------------
# JLCPCB placement rotation.  KiCad's zero for a footprint and JLCPCB's zero
# for the same part in their feeder are different things, and the offset is a
# property of THEIR library: it cannot be derived from anything here.  The
# only authority is their "Confirm parts placement" preview.
#
# So this table is SHORT on purpose.  It holds corrections that were read off
# a real preview, and nothing else.  The GPSDO board took its numbers from a
# third-party table instead and got two wrong, one of them on 59 placements.
# Everything not listed goes into PLACEMENT_CHECKS.txt to be looked at.
# Positive is counter-clockwise, which is both KiCad's sign and JLCPCB's.
# "90 clockwise" therefore lands here as 270.
#
#   footprint: (correction, confidence, who said so and what they saw)
JLC_ROTATION = {
    "SOT-23-5":
        (180, "sure", "GPSDO board's preview, where this footprint appears 59 "
              "times.  Not contradicted on this board: it was already "
              "corrected in the CPL Jason uploaded and he did not flag it"),
    # Zero, and checked.  All eight of these are on the bottom and all eight
    # were read in the preview: the vertical ones were right and the
    # horizontal ones were wrong, which is what identified BOTTOM_FLIP.  The
    # footprint itself needs no correction -- the error was the placement
    # frame, not JLCPCB's part.
    "D_SOD-523":
        (0, "read-twice", "Jason, bottom preview: \"The ones oriented "
            "vertically are correct: D10 D11 D13.  The horizontal ones are "
            "incorrect: D6 D7 D8 D9 D12\".  Fixed by BOTTOM_FLIP, not by a "
            "correction here"),
    "VSSOP-8_2.3x2mm_P0.5mm":
        (180, "sure", "Jason, JLCPCB placement preview: \"U6 needs an "
              "additional 180 degree rotation\""),
    "Texas_DRT-3":
        (270, "sure-on-top", "Jason: \"U7,U8 need 90 clockwise\".  U7 and U8 "
              "are the TOP-side pair.  U5 and U10 are the same footprint on "
              "the BOTTOM and were not in view -- see PLACEMENT_CHECKS"),
    "TSOP-II-54_22.2x10.16mm_P0.8mm":
        (270, "sure", "Jason: \"U11 needs 90 clockwise\""),
    "QFN-20-1EP_4x4mm_P0.5mm_EP2.5x2.5mm":
        # 180 on the first reading, then +90 CCW more on the second.  The
        # board wants U9's pin 1 at the SOUTH-WEST corner -- pad 1 is 1.00 mm
        # west and 1.94 mm south of centre, and the library's own triangle is
        # 2.28 west and 2.11 south, so both agree.  With 180 applied JLCPCB's
        # preview still showed their pin 1 at the north-west.  Adding to the
        # rotation walks pin 1 counter-clockwise, SE -> NE -> NW -> SW, so
        # NW needs one more quarter turn to reach SW.
        (270, "read-twice", "Jason, second preview: \"rotate U9 an additional "
              "90 degrees CCW so that the purple dot will line up with the "
              "silkscreen triangle in the SW\".  First reading was 180"),
    "SOIC-8_5.3x5.3mm_P1.27mm":
        (270, "sure", "Jason, first preview: \"U12 probably needs 90 "
              "clockwise if its pin 1 is supposed to be NE\".  Confirmed on "
              "the second: \"U12, the SOIC8, now looks right\""),
    # ZERO, and listed rather than left out.  Absent from this table means
    # nobody has looked; a zero here means somebody looked twice and it needs
    # nothing.  First reading was "seems to need 90 counter clockwise, but
    # it's hard to tell with all of the dots" -- there were thirteen dots
    # then and there is one now.  Second reading, with the correction
    # applied: "should still be rotated 90 CW more", and 90 CCW then 90 CW is
    # where it started.  It agrees with the geometry: pin 1 is Y1's
    # south-west corner, the preview showed their dot at the south-east, and
    # south-east turned a quarter clockwise is south-west.
    "Oscillator_SMD_SiT_PQFN-4Pin_2.5x2.0mm":
        (0, "read-twice", "Jason, second preview: \"Y1 seems wrong like it "
            "should still be rotated 90 CW more than it is in the corrected "
            "CPL\".  First reading was 90 CCW; the two cancel"),
}
# The HRO USB-C's ROTATION needs nothing: right on Jason's Lorenz attractor board,
# built by JLCPCB, and in GPiBridge's preview.  Its
# POSITION did: in both previews it hung off the board edge and its pads
# missed ours ("they put the USB low and I have to tell them to move it up",
# Lorenz; "sticking too far off the board ... This has been true for every
# USB-C connector", GPiBridge, 2026-10-06).  The Lorenz board's answer, that
# nothing in a CPL can address their model's origin, was wrong: their origin
# for C165948 is 1.572 mm from KiCad's, towards the pad row, and the JLCPCB
# CPL now puts the part there (make_release.py, from footprint_check.py's datum).
JLC_ROTATION["USB_C_Receptacle_HRO_TYPE-C-31-M-12"] = (
    0, "built", "Lorenz board and GPiBridge's preview: the rotation right; the position needs the "
       "datum shift, 1.572 mm, which the JLCPCB CPL now carries")

# PER PART, by LCSC code.  JLCPCB's library is drawn part by part, so two
# parts on one KiCad footprint can need different corrections, and on this
# board they do: JLCPCB draws the SN75161B upright, as KiCad does, and the
# SN75160B lying down.
#
# These were PREDICTED, then read: Jason checked GPiBridge rev A's preview on
# 2026-10-06, "For the standard release, all of the rotations were correct":
# 12 placements of these 11 part numbers.  The prediction: JLCPCB's own
# drawing of each part (its EasyEDA land pattern, which
# mfg/footprint_check.py fetches) is turned until it lies on our footprint;
# the correction is minus that turn.  Turned
# by PIN NUMBER where the numbers mean the same thing (chips, transistors,
# connectors), and by the POLARITY MARK drawn on it where JLCPCB numbers the
# pads its own way: their yellow and green LEDs call the cathode pad 2, and
# their inductor has its dot at pad 2 where Raspberry Pi's has it at pad 1.
#
# The method was tested (2026-10-06) against the top-side corrections in
# JLC_ROTATION, which Jason read off the Icepi Zero and GPSDO previews:
# Texas_DRT-3 270, SOT-23-5 180, VSSOP-8 180, QFN-20 270, TSOP-II-54 270,
# SOIC-8 270, the SiT oscillator 0.  It reproduced every one, for each of the
# 14 part numbers that use those 7 footprints on the Icepi Zero, GPSDO and
# ECP5-2ADC-2DAC boards.  It is untested on the bottom side, where GPiBridge
# places nothing.  The preview is still the authority: when somebody has looked,
# change "predicted" to what they saw.
#
#   LCSC code: (correction, confidence, the part and why)
JLC_ROTATION_BY_PART = {
    "C41378174": (0, "read", "RP2354A, U1: all 61 pads line up by number; their pin-1 dot is at pin 1"),
    "C2671348": (0, "read", "SN75161B, U3: JLCPCB draws it upright, pin 1 top left, as KiCad does"),
    "C882412": (270, "read", "SN75160B, U2: JLCPCB draws it lying down (pin 1 bottom left), a quarter "
                                  "turn from KiCad's; the same footprint as U3 and NOT the same correction"),
    "C15127": (180, "read", "AO3401A, Q1: JLCPCB's pin 1 is bottom right where KiCad's is top left; "
                                 "their dot is at pin 1"),
    "C8545": (180, "read", "2N7002, Q2: as Q1"),
    "C5446": (180, "read", "XC6206, U4: as Q1"),
    "C160389": (180, "read", "BM03B, J3 and J4: JLCPCB's pin 1 is at the right where KiCad's is at the "
                                  "left; their dot is at pin 1"),
    # Rev A was BUILT with C2042572 (TDK VLS201612HBX-3R3M-1, no polarity mark, no correction to read),
    # JLCPCB's substitution after the order (2026-10-18); the entry below stays for the AOTA the design names.
    "C42411119": (180, "read", "AOTA inductor, L1, by its polarity dot: JLCPCB draws the dot at their "
                                    "pad 2, Raspberry Pi's footprint at pad 1.  By pad number it would be 0, "
                                    "with the dot at the wrong end"),
    "C2296": (0, "read", "yellow LED, D1, by the cathode mark: on the left in both drawings.  JLCPCB "
                              "numbers the cathode pad 2, so a fit by pad number says 180, which would "
                              "reverse it"),
    "C2297": (0, "read", "green LED, D2: as D1"),
    "C84256": (0, "read", "red LED, D3: cathode mark and pad 1 on the left in both drawings"),
    # rev B (2026-11-21): PREDICTED from JLCPCB's drawings, not yet seen in a preview
    "C130719": (0, "predicted", "red 0402 LED (rev B): cathode mark and pad 1 on the left in both drawings"),
    "C130723": (0, "predicted", "green 0402 LED (rev B): as the red"),
    "C130721": (0, "predicted", "yellow 0402 LED (rev B), by the cathode mark: on the left in both drawings.  "
                                "JLCPCB numbers its cathode pad 2, so a fit by pad number says 180, which would "
                                "reverse it (rev A's yellow LED, C2296, was the same)"),
    "C2689964": (0, "predicted", "vertical USB-C (rev B): all 16 contacts and 4 shell slots line up by number"),
    # BenchRF rev A (2026-12-28): Jason's screenshots of the preview, each dot or sign put on the board and held against the
    # nearest pad (pin 1's in every case). All had been predicted by pin number from JLCPCB's drawings, and all were right.
    "C535146": (0, "read", "ESD103-B1, D1-D8: lies on its two pads (it has no polarity)"),
    "C461221": (0, "read", "PESD5V0R1BSF, D41 and D42: lies on its two pads (it has no polarity)"),
    "C7519": (270, "read", "USBLC6-2SC6, D51: the dot at pin 1 (in the picture of the whole board)"),
    "C64885": (0, "read", "B5819W, D90: their minus at the cathode, 5V_REG"),
    "C95872": (0, "read", "M7, D100: their minus at the cathode, VLED"),
    "C52917434": (0, "read", "WS2812B-2020-V6, D101-D123: their DI, DO, plus and minus at our LED_7, LED_8, VLED and GND"),
    "C382278": (0, "read", "0R47 0805, R908: along its pads"),
    "C25725": (90, "read", "4x10k array, RN11-RN58: four ends over four pads on both sides"),
    "C10429": (270, "read", "SN74LVC2G17 SOT-23-6, U5: the dot at pin 1"),
    "C5121458": (0, "read", "PE42482, U11-U58: the dot at pin 1, on eight of the 26, turned both ways"),
    "C470929": (270, "read", "PE43711, U61 and U62: the dot at pin 1"),
    "C578693": (270, "read", "AD8317, U64: the dot at pin 1"),
    "C7458627": (0, "read", "MAX2871, U65: the dot at pin 1"),
    "C730243": (270, "read", "74HC595BQ, U75, U76, U80, U81: the dot at pin 1"),
    "C701650": (270, "read", "ADS7828, U91: the dot at pin 1"),
    "C699536": (0, "read", "TMP117, U93: the dot at pin 1"),
    "C2058050": (270, "read", "TLV9004 TSSOP-14, U97 and U98: the dot at pin 1"),
    "C5128505": (0, "read", "12 MHz crystal, Y1: its long side along ours, the dot at pin 1"),
    "C70743": (0, "read", "25 MHz oscillator, Y2: the dot at pin 1"),
}

# BOTTOM-SIDE PLACEMENTS ARE MIRRORED: rot -> 180 - rot, and it is CONFIRMED.
#
# KiCad reports a bottom footprint's angle in the board's top-view frame.
# JLCPCB wants it the other way up.  The transform is not a negation, which
# is what I guessed first and what the diodes refuted: it is 180 - rot, whose
# fixed points are 90 and 270 rather than 0 and 180.
#
# It is the unique transform consistent with every bottom-side observation
# anybody has made on this board, and there are ten of them:
#
#   must change by 180   D6 180, D7 0, D8 0, D9 180, D12 0   Jason: the
#                        horizontal diodes are the wrong ones
#   must NOT change      D10 90, D11 90, D13 270             the vertical
#                        ones are right
#   must NOT change      U5 270, U10 90                      confirmed good
#                        earlier, and they carry a +270 footprint correction
#
# Negation fits none of it.  Adding 180 fits none of it.  180 - rot fits all
# ten, and only when it is applied to the NATIVE angle BEFORE the per-
# footprint correction -- applied afterwards it moves U5 and U10, which are
# known good.  That ordering is also the one that makes sense: the mirror is
# a property of how bottom-side geometry maps into their frame, and the
# footprint correction is a property of their parts library.  Coordinate
# first, library offset on top.
#
# My prediction was the exact opposite of what Jason saw, which is worth more
# than a confirmation would have been: a negation and a flip are
# indistinguishable on 0 and 180, and every bottom part checked before the
# diodes happened to sit there.
BOTTOM_FLIP = True

# Two-terminal and unpolarised: which way round is not a question.
ROTATION_NA = ("R_0402_1005Metric", "R_0201_0603Metric", "C_0402_1005Metric",
               "C_0603_1608Metric", "L_0805_2012Metric",
               # the ECP5-2ADC-2DAC board's two-terminal parts (the 4030 inductor and the 1812 fuse have two). A 3225 crystal
               # is not one of them: half a turn is nothing, but a quarter turn still touches all four lands, and then the
               # crystal lies on the can's pads (BenchPower, 2026-12-28)
               "R_0603_1608Metric", "C_0402_1005Metric_BGA", "C_0805_2012Metric", "C_1206_3216Metric",
               "L_0603_1608Metric", "Fuse_1812_4532Metric", "IND-SMD_L4.0-W4.0",
               "SW-SMD_L3.9-W3.0-P4.45",
               # GPiBridge's: two-terminal parts, Raspberry Pi's 0402 footprints, and the BOOT button
               # (two pads, the same either way round)
               "R_0402_RPi", "C_0402_RPi", "C_0402_RPi_wide", "SW_SPST_TS-1088-xR020")

def base(footprint):
    """Rev B's "_Tight" footprints are KiCad's with only the courtyard redrawn: the
    pads, and so every reading made on the original, are the same."""
    return footprint[:-len("_Tight")] if footprint.endswith("_Tight") else footprint


def correction(footprint, code=None):
    """(degrees, confidence, why) for one part: per part first, then per footprint."""
    if code in JLC_ROTATION_BY_PART:
        return JLC_ROTATION_BY_PART[code]
    return JLC_ROTATION.get(base(footprint), (0, "none", ""))


def cpl_rotation(native_deg, side, footprint, code=None):
    """The number that goes in JLCPCB's CPL for one placement.

    `native_deg` is KiCad's own footprint orientation, `side` is "top" or
    "bottom", `footprint` is the footprint's short name, `code` its LCSC code.
    """
    rot = float(native_deg) % 360.0
    if BOTTOM_FLIP and side == "bottom":
        rot = (180.0 - rot) % 360.0
    rot = (rot + correction(footprint, code)[0]) % 360.0
    return round(rot, 4)


def checked(footprint, code=None):
    """Has anybody looked at this part in a placement preview?"""
    if code in JLC_ROTATION_BY_PART:
        return JLC_ROTATION_BY_PART[code][1] != "predicted"
    return base(footprint) in JLC_ROTATION or base(footprint) in ROTATION_NA


def symmetric(footprint):
    """Two pads, or symmetric: no rotation to get wrong."""
    return base(footprint) in ROTATION_NA


# The ten bottom-side readings BOTTOM_FLIP was derived from, kept so the rule
# can be re-checked rather than re-believed.  (ref, native, side, must_move)
EVIDENCE = [
    ("D6", 180, "bottom", True), ("D7", 0, "bottom", True),
    ("D8", 0, "bottom", True), ("D9", 180, "bottom", True),
    ("D12", 0, "bottom", True), ("D10", 90, "bottom", False),
    ("D11", 90, "bottom", False), ("D13", 270, "bottom", False),
    ("U5", 270, "bottom", False), ("U10", 90, "bottom", False),
]
EVIDENCE_FP = {"D6": "D_SOD-523", "D7": "D_SOD-523", "D8": "D_SOD-523",
               "D9": "D_SOD-523", "D12": "D_SOD-523", "D10": "D_SOD-523",
               "D11": "D_SOD-523", "D13": "D_SOD-523",
               "U5": "Texas_DRT-3", "U10": "Texas_DRT-3"}


def self_test():
    """Re-check the rule against every reading it was derived from."""
    bad = 0
    for ref, native, side, must_move in EVIDENCE:
        fp = EVIDENCE_FP[ref]
        before = (float(native) + (JLC_ROTATION.get(fp, (0,))[0])) % 360.0
        after = cpl_rotation(native, side, fp)
        moved = round((after - before) % 360.0) == 180
        if moved != must_move:
            print("  %-5s expected %s, got %s" %
                  (ref, "a 180 flip" if must_move else "no change",
                   "a 180 flip" if moved else "no change"))
            bad += 1
    print("%d of %d bottom-side readings still satisfied"
          % (len(EVIDENCE) - bad, len(EVIDENCE)))
    return bad


if __name__ == "__main__":
    sys.exit(1 if self_test() else 0)
