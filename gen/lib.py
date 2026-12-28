#!/usr/bin/env python3
"""Part types for the model (gen/model.py): every part on the board, its pins as its data sheet gives them, its JLCPCB
code. The three RF chips shared with CostasLink-FMC come from its checked transcriptions (gen/parts/*.json). Data sheets:
docs/DATASHEETS.md. tools/pin_audit re-reads each pin table against the data sheet's text.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import board_info as BI                                                 # noqa: E402
import pins as PINS                                                     # noqa: E402
from model import (PartType, Pin, Level, two_pin, PWR, GND, IN, OUT, IO, OD, PAS, ANA, NC, CMOS_IN)   # noqa: E402

LIB = BI.NAME
SW_FP = LIB + ":pSemi_QFN-24-1EP_4x4mm_P0.5mm_EP2.75mm"

# ---- two-pin parts: value -> (JLCPCB code, maker's number). Basic parts where one exists. The 49.9 ohm is the one that a +20 dBm signal
# warms most (about 70 mW, a load behind two switches): TNPW0402 e3 stands 0.105 W at 70 C (its "power" mode). The 100 and 24.9 ohm take 8/9 of what
# arrives, up to 89 mW less the switches' loss: the same TNPW for the 100, and Panasonic's ERJ2RK (0.1 W, 1 %) for the 24.9
R_CODES = {
    ("49R9 0.1%", "0402"): ("C2073524", "TNPW040249R9BEED"), ("100R 0.1%", "0402"): ("C844260", "TNPW0402100RBEED"),
    ("24R9", "0402"): ("C2079459", "ERJ2RKF24R9X"), ("100k 0.1%", "0402"): ("C852472", "RT0402BRD07100KL"),
    ("0R47", "0805"): ("C382278", "FBF05FT-R470-00L"),       # 0.25 W, in the 5 V
    ("16R5", "0402"): (None, ""), ("82R5", "0402"): (None, ""), ("93R1", "0402"): (None, ""), ("52R3", "0402"): (None, ""),
    ("510R", "0402"): (None, ""), ("820R", "0402"): (None, ""), ("2k", "0402"): (None, ""),
    ("27R", "0402"): ("C25100", "0402WGF270JTCE"), ("33R", "0402"): ("C25105", "0402WGF330JTCE"),
    ("100R", "0402"): ("C25076", "0402WGF1000TCE"),
    ("1k", "0402"): ("C11702", "0402WGF1001TCE"), ("4k7", "0402"): ("C25900", "0402WGF4701TCE"),
    ("5k1", "0402"): ("C25905", "0402WGF5101TCE"), ("10k", "0402"): ("C25744", "0402WGF1002TCE"),
    ("100k", "0402"): ("C25741", "0402WGF1003TCE"), ("49k9", "0402"): ("C25897", "0402WGF4992TCE"), ("1M1", "0402"): ("C133039", "0402WGF1104TCE"),
    ("2k2", "0402"): ("C25879", "0402WGF2201TCE"), ("330R", "0402"): ("C25104", "0402WGF3300TCE"),
}
C_CODES = {
    ("10n 50V", "0402"): ("C15195", "CL05B103KB5NNNC"), ("100n", "0402"): ("C1525", "CL05B104KO5NNNC"),
    ("100p", "0402"): ("C1546", "0402CG101J500NT"), ("15p", "0402"): ("C1548", "0402CG150J500NT"), ("22p", "0402"): ("C1555", "0402CG220J500NT"),
    ("1u", "0402"): ("C52923", "CL05A105KA5NQNC"), ("4u7", "0402"): ("C23733", "CL05A475MP5NRNC"),
    ("10u", "0603"): ("C19702", "CL10A106KP8NNNC"),
    ("47n", "0402"): (None, ""), ("330p", "0402"): (None, ""), ("6n8", "0402"): (None, ""), ("150p", "0402"): (None, ""),
    ("10n", "0402"): ("C15195", "CL05B103KB5NNNC"), ("1n", "0402"): (None, ""),
}
_codes = os.path.join(HERE, "passive_codes.json")       # the rest, chosen by tools/pick_passives.py from JLCPCB's shelf
if os.path.exists(_codes):
    for k, v in json.load(open(_codes)).items():
        kind, val, size = k.split("|")
        (R_CODES if kind == "R" else C_CODES)[(val, size)] = tuple(v)


def R(value, package="0402"):
    code, mpn = R_CODES[(value, package)]
    p = two_pin("R", value, package, lcsc=code or "")
    p.mpn = mpn
    return p


def C(value, package="0402"):
    code, mpn = C_CODES[(value, package)]
    p = two_pin("C", value, package, lcsc=code or "")
    p.mpn = mpn
    return p


def rpi(ptype):
    """The same part on Raspberry Pi's own land for the RP2350's core regulator: the capacitors' pads stand farther apart, so that
    the switching node's copper passes between them (with KiCad's pads it is cut in two)."""
    ptype.footprint = {"R": "BenchRF:R_0402_RPi", "C": "BenchRF:C_0402_RPi_wide"}[ptype.prefix]
    return ptype


def FB():
    p = two_pin("FB", "600R", "0603", lcsc="C1002")
    p.mpn = "GZ1608D601TF"
    return p


def rarray():
    """Four isolated 10 k in one 0402 x 4 body (UNI-ROYAL 4D02WGJ0103TCE): element k between pins k and 9 - k."""
    return PartType("4x10k", [Pin(k, str(k), PAS) for k in range(1, 9)], mpn="4D02WGJ0103TCE", lcsc="C25725",
                    footprint="Resistor_SMD:R_Array_Convex_4x0402", prefix="RN", provisional=False,
                    cite="rarray4x10k_C25725.pdf", desc="four isolated resistors")


def sma():
    """Amphenol RF 132322: an end-launch SMA jack, 50 ohm, DC-18 GHz, VSWR 1.3 max, for a 1.57 mm board. Pin 1 the centre
    (a pad at the board's edge, no hole), pin 2 the four ground pads, two on each face."""
    return PartType("SMA", [Pin(1, "SIG", ANA), Pin(2, "GND", GND)], mpn="132322", lcsc="C42394535",
                    footprint=LIB + ":SMA_EndLaunch_Amphenol_132322", prefix="J", provisional=False,
                    cite="amphenol_132322_C42394535.pdf", desc="SMA jack, end launch")


# ---- the switch (PE42482, DOC-75785-5). The PE42582 drops in: pin 7 is then an optional negative supply, grounded in
# normal use, as here
_CTL = dict(vih=Level(v=1.17), vil=Level(v=0.6), abs_v=3.6, above_rail=1e9)


def pe42482():
    pins = [Pin(1, "LS", IN, "VDD", **_CTL), Pin(8, "VDD", PWR)]
    pins += [Pin(8 + k, "V%d" % k, IN, "VDD", **_CTL) for k in (1, 2, 3, 4)]
    rf = {"RFC": 22, "RF1": 24, "RF2": 2, "RF3": 4, "RF4": 6, "RF5": 13, "RF6": 15, "RF7": 17, "RF8": 19}
    pins += [Pin(n, name, ANA) for name, n in rf.items()]
    pins += [Pin(n, "GND", GND) for n in (3, 5, 7, 14, 16, 18, 21, 23)] + [Pin(20, "NC", GND), Pin(25, "EP", GND)]
    return PartType("PE42482", sorted(pins, key=lambda p: int(p.num)), mpn="PE42482A-X", lcsc="C5121458", footprint=SW_FP,
                    supplies={"VDD": dict(vmin=2.3, vmax=5.5, absmax=5.5, cite="Table 2: 2.3 to 5.5 V")},
                    current={"VDD": 0.12}, provisional=False, cite="pe42482ds.pdf: pin table, Tables 1, 2 and 5",
                    desc="SP8T RF switch, absorptive, 10 MHz to 8 GHz")


# ---- logic and housekeeping
def hc595():
    ci = dict(CMOS_IN, above_rail=0.5)
    co = dict(voh=Level(below=0.45), vol=Level(v=0.4), voh_light=Level(below=0.1), vol_light=Level(v=0.1))
    pins = [Pin(15, "Q0", OUT, "VCC", hiz=True, **co)] + [Pin(k, "Q%d" % k, OUT, "VCC", hiz=True, **co) for k in range(1, 8)]
    pins += [Pin(8, "GND", GND), Pin(9, "Q7S", OUT, "VCC", **co), Pin(10, "MR", IN, "VCC", **ci),
             Pin(11, "SHCP", IN, "VCC", **ci), Pin(12, "STCP", IN, "VCC", **ci), Pin(13, "OE", IN, "VCC", **ci),
             Pin(14, "DS", IN, "VCC", **ci), Pin(16, "VCC", PWR), Pin(17, "EP", GND)]
    return PartType("74HC595BQ", pins, mpn="74HC595BQ,115", lcsc="C730243",
                    footprint="Package_DFN_QFN:DHVQFN-16-1EP_2.5x3.5mm_P0.5mm_EP1x2mm",
                    supplies={"VCC": dict(vmin=2.0, vmax=6.0, absmax=7.0, cite="Table 5: 2.0 to 6.0 V")},
                    current={"VCC": 0.01}, provisional=False, cite="74hc595bq_C730243.pdf Table 2", desc="shift register")


def ads7828():
    ci = dict(vih=Level(frac=0.7), vil=Level(frac=0.3), above_rail=0.5)
    pins = [Pin(k + 1, "CH%d" % k, ANA) for k in range(8)]
    pins += [Pin(9, "GND", GND), Pin(10, "REF", ANA), Pin(11, "COM", ANA), Pin(12, "A0", IN, "VDD", **ci),
             Pin(13, "A1", IN, "VDD", **ci), Pin(14, "SCL", IN, "VDD", **ci), Pin(15, "SDA", OD, "VDD"), Pin(16, "VDD", PWR)]
    return PartType("ADS7828", pins, mpn="ADS7828EB/2K5", lcsc="C701650", footprint="Package_SO:TSSOP-16_4.4x5mm_P0.65mm",
                    supplies={"VDD": dict(vmin=2.7, vmax=5.25, absmax=6.0, cite="electrical characteristics, +2.7V")},
                    current={"VDD": 0.3}, provisional=False, cite="ads7828_C701650.pdf page 2", desc="12-bit, 8-channel I2C ADC")


def tlv9004():
    """Four rail-to-rail CMOS op amps. Its inputs take 5 pA, and 10 mA into their clamps with or without power."""
    pins = [Pin(4, "V+", PWR), Pin(11, "V-", GND)]
    for k, (o, m, p) in enumerate(((1, 2, 3), (7, 6, 5), (8, 9, 10), (14, 13, 12))):
        pins += [Pin(o, "OUT%d" % (k + 1), ANA), Pin(m, "IN%d-" % (k + 1), ANA), Pin(p, "IN%d+" % (k + 1), ANA)]
    return PartType("TLV9004", pins, mpn="TLV9004IPWR", lcsc="C2058050", footprint="Package_SO:TSSOP-14_4.4x5mm_P0.65mm",
                    supplies={"V+": dict(vmin=1.8, vmax=5.5, absmax=6.0, cite="tlv9004 section 7.1, 7.3")}, current={"V+": 0.24},
                    provisional=False, cite="tlv9004_C2058050.pdf, pin functions, TLV9004, TSSOP", desc="quad op amp, rail to rail")


def tmp117():
    ci = dict(vih=Level(frac=0.7), vil=Level(frac=0.3), abs_v=6.0, above_rail=1e9)
    return PartType("TMP117", [Pin(1, "SCL", IN, "V+", **ci), Pin(2, "GND", GND), Pin(3, "ALERT", OD, "V+"),
                               Pin(4, "ADD0", IN, "V+", **ci), Pin(5, "V+", PWR), Pin(6, "SDA", OD, "V+"), Pin(7, "EP", GND)],
                    mpn="TMP117AIDRVR", lcsc="C699536", footprint="Package_SON:WSON-6-1EP_2x2mm_P0.65mm_EP1x1.6mm",
                    supplies={"V+": dict(vmin=1.7, vmax=5.5, absmax=6.0, cite="tmp117.pdf 6.3")}, current={"V+": 0.14},
                    provisional=False, cite="tmp117.pdf Table 5-1, DRV package", desc="temperature sensor, 0.1 C")


def w25q128():
    ci = dict(vih=Level(frac=0.7), vil=Level(frac=0.3), above_rail=0.4)
    co = dict(voh=Level(below=0.2), vol=Level(v=0.2), hiz=True)
    return PartType("W25Q128JV", [Pin(1, "CS", IN, "VCC", **ci), Pin(2, "DO", OUT, "VCC", **co), Pin(3, "WP", IN, "VCC", **ci),
                                  Pin(4, "GND", GND), Pin(5, "DI", IN, "VCC", **ci), Pin(6, "CLK", IN, "VCC", **ci),
                                  Pin(7, "HOLD", IN, "VCC", **ci), Pin(8, "VCC", PWR)],
                    mpn="W25Q128JVSIQ", lcsc="C97521", footprint="Package_SO:SOIC-8_5.3x5.3mm_P1.27mm",
                    supplies={"VCC": dict(vmin=2.7, vmax=3.6, absmax=4.6, cite="W25Q128JV data sheet 9.1, 9.2")},
                    current={"VCC": 5.0}, provisional=False, cite="W25Q128JVSIQ_C97521.pdf 3.2, SOIC 208-mil", desc="16 MB flash")


def tps7a20():
    return PartType("TPS7A2033", [Pin(1, "IN", PWR), Pin(2, "GND", GND),
                                  Pin(3, "EN", IN, "IN", vih=Level(v=0.9), vil=Level(v=0.3), abs_v=6.5, above_rail=1e9),
                                  Pin(4, "NC", NC), Pin(5, "OUT", ANA)],
                    mpn="TPS7A2033PDBVR", lcsc="C2862740", footprint="Package_TO_SOT_SMD:SOT-23-5",
                    supplies={"IN": dict(vmin=1.6, vmax=6.0, absmax=6.5, cite="tps7a20 5.1, 5.3")}, current={"IN": 0.007},
                    provisional=False, cite="tps7a20_C2862740.pdf section 4, DBV", desc="3.3 V, 300 mA, 7 uV rms LDO")


def lvc2g17():
    s = dict(vih=Level(v=2.0), vil=Level(v=0.7), abs_v=6.5, above_rail=1e9)
    co = dict(voh=Level(below=0.7), vol=Level(v=0.4), voh_light=Level(below=0.1), vol_light=Level(v=0.1))
    return PartType("SN74LVC2G17", [Pin(1, "1A", IN, "VCC", **s), Pin(2, "GND", GND), Pin(3, "2A", IN, "VCC", **s),
                                    Pin(4, "2Y", OUT, "VCC", **co), Pin(5, "VCC", PWR), Pin(6, "1Y", OUT, "VCC", **co)],
                    mpn="SN74LVC2G17DBVR", lcsc="C10429", footprint="Package_TO_SOT_SMD:SOT-23-6",
                    supplies={"VCC": dict(vmin=1.65, vmax=5.5, absmax=6.5, cite="sn74lvc2g17 5.1, 5.3")}, current={"VCC": 0.01},
                    provisional=False, cite="sn74lvc2g17_C10429.pdf pin table", desc="two Schmitt buffers, inputs to 5.5 V")


def osc25():
    return PartType("25 MHz", [Pin(1, "OE", IN, "VDD", vih=Level(frac=0.7), vil=Level(frac=0.3), above_rail=0.3),
                               Pin(2, "GND", GND), Pin(3, "OUT", OUT, "VDD", voh=Level(frac=0.9), vol=Level(frac=0.1)),
                               Pin(4, "VDD", PWR)],
                    mpn="SIT1602AI-22-33E-25.000000D", lcsc="C70743", prefix="Y",
                    footprint="Oscillator:Oscillator_SMD_SiT_PQFN-4Pin_3.2x2.5mm",
                    supplies={"VDD": dict(vmin=2.97, vmax=3.63, absmax=4.0, cite="sit1602.pdf Table 1")}, current={"VDD": 3.8},
                    provisional=False, cite="sit1602.pdf Table 2", desc="oscillator, 3.3 V, 3.2 x 2.5 mm")


def ws2812():
    """WS2812B-2020-V6. DIN high from 0.55 VDD: 2.75 V at 5 V, so a 3.3 V pin drives it."""
    return PartType("WS2812B-2020", [Pin(1, "DO", OUT, "VDD", voh=Level(below=0.5), vol=Level(v=0.5)), Pin(2, "GND", GND),
                                     Pin(3, "DI", IN, "VDD", vih=Level(frac=0.55), vil=Level(v=0.7), above_rail=0.7),
                                     Pin(4, "VDD", PWR)],
                    mpn="WS2812B-2020-V6", lcsc="C52917434", footprint="LED_SMD:LED_WS2812B-2020_PLCC4_2.0x2.0mm", prefix="D",
                    supplies={"VDD": dict(vmin=3.3, vmax=5.3, absmax=5.5, cite="ws2812b-2020-v6: +3.3 to +5.3 V")},
                    current={"VDD": 1.5}, provisional=False, cite="ws2812b-2020-v6_C52917434.pdf page 2", desc="RGB LED, one wire")


def esd_rf():
    """Infineon ESD103-B1-02EL: +-15 V working, 21 V trigger, 0.13 pF typical and 0.2 pF maximum."""
    p = two_pin("D", "ESD103-B1", LIB + ":Infineon_TSLP-2-20", lcsc="C535146")
    p.mpn, p.footprint = "ESD103-B1-02EL E6327", LIB + ":Infineon_TSLP-2-20"
    return p


def esd_io():
    """Nexperia PESD5V0R1BSF: 5 V bidirectional, for the trigger jacks."""
    p = two_pin("D", "PESD5V0R1BSF", "Diode_SMD:Nexperia_DSN0603-2_0.6x0.3mm_P0.4mm", lcsc="C461221")
    p.mpn, p.footprint = "PESD5V0R1BSFYL", "Diode_SMD:Nexperia_DSN0603-2_0.6x0.3mm_P0.4mm"
    return p


def led_diode():
    """M7: an ordinary 1 A silicon rectifier in the LEDs' supply. Not a Schottky: dark LEDs draw microamps, and the drop is
    wanted then too. KiCad's D_SMA: pad 1 is the cathode."""
    return PartType("M7", [Pin(1, "K", PAS), Pin(2, "A", PAS)], mpn="M7", lcsc="C95872", footprint="Diode_SMD:D_SMA",
                    prefix="D", provisional=False, cite="JLCPCB's listing: 1 A, 1 kV, 1.1 V at 1 A", desc="rectifier diode")


def schottky():
    """A 1 A, 40 V Schottky between the USB's 5 V and the regulators. KiCad's D_SOD-123: pad 1 is the cathode."""
    return PartType("B5819W", [Pin(1, "K", PAS), Pin(2, "A", PAS)], mpn="B5819W", lcsc="C64885", footprint="Diode_SMD:D_SOD-123",
                    prefix="D", provisional=False, cite="JLCPCB's listing: 1 A, 40 V, 0.6 V at 1 A", desc="Schottky diode")


def usblc6():
    return PartType("USBLC6-2SC6", [Pin(1, "IO1", ANA), Pin(2, "GND", GND), Pin(3, "IO2", ANA), Pin(4, "IO2B", ANA),
                                    Pin(5, "VBUS", ANA), Pin(6, "IO1B", ANA)], mpn="USBLC6-2SC6", lcsc="C7519",
                    footprint="Package_TO_SOT_SMD:SOT-23-6", provisional=False, prefix="D", cite="usblc6.pdf figure 1",
                    desc="USB ESD protection")


def usb_c():
    a = [("A1", "GND", GND), ("A4", "VBUS", ANA), ("A5", "CC1", ANA), ("A6", "DP", ANA), ("A7", "DM", ANA), ("A8", "SBU1", NC),
         ("A9", "VBUS", ANA), ("A12", "GND", GND), ("B1", "GND", GND), ("B4", "VBUS", ANA), ("B5", "CC2", ANA), ("B6", "DP", ANA),
         ("B7", "DM", ANA), ("B8", "SBU2", NC), ("B9", "VBUS", ANA), ("B12", "GND", GND), ("SH", "SHIELD", GND)]
    return PartType("USB-C", [Pin(*p) for p in a], mpn="TYPE-C-31-M-12", lcsc="C165948",
                    footprint="Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12", prefix="J", provisional=False,
                    cite="GPiBridge gen/parts.py USBC, built", desc="USB-C receptacle, USB 2.0")


def jst_debug():
    return PartType("DEBUG", [Pin(1, "SWCLK", ANA), Pin(2, "GND", GND), Pin(3, "SWDIO", ANA), Pin("MP", "MP", GND)],
                    mpn="BM03B-SRSS-TB(LF)(SN)", lcsc="C160389", prefix="J", provisional=False,
                    footprint="Connector_JST:JST_SH_BM03B-SRSS-TB_1x03-1MP_P1.00mm_Vertical",
                    cite="Raspberry Pi's debug connector; GPiBridge, built", desc="Raspberry Pi debug connector")


def button():
    return PartType("button", [Pin(1, "1", PAS), Pin(2, "2", PAS)], mpn="TS-1088-AR02016", lcsc="C720477", prefix="SW",
                    footprint="Button_Switch_SMD:SW_SPST_TS-1088-xR020", provisional=False, cite="GPiBridge, built", desc="button")


def crystal():
    """Not Raspberry Pi's crystal, Abracon ABM8-272-T3 (C20625731, 50 ohm at most): JLCPCB had promised 185 more than it had on 2026-12-27.
    This one is made for 12 pF, so it runs about 60 ppm fast; it has 65 ohm at most, but so little capacitance across it that it asks no more
    of the chip than theirs: sim/spice/inout.py crystal. Found by BenchPower's session."""
    return PartType("12 MHz", [Pin(1, "1", ANA), Pin(2, "GND", GND), Pin(3, "3", ANA), Pin(4, "GND", GND)],
                    mpn="X322541201210A", lcsc="C5128505", footprint="Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm", prefix="Y",
                    provisional=False, cite="Starwave's data sheet, in place of Raspberry Pi's ABM8-272-T3: sim/spice/inout.py", desc="12 MHz crystal, 12 pF")


def core_inductor():
    p = two_pin("L", "3u3", LIB + ":L_Abracon_AOTA-B201610_RPi", lcsc="C42411119")
    p.mpn, p.footprint = "AOTA-B201610S3R3-101-T", LIB + ":L_Abracon_AOTA-B201610_RPi"
    return p


def test_pad():
    return PartType("TP", [Pin(1, "1", ANA)], footprint="TestPoint:TestPoint_Pad_D1.0mm", prefix="TP", provisional=False,
                    cite="a bare pad", desc="test pad")


def rp2354a():
    ci = dict(vih=Level(v=2.0), vil=Level(v=0.8), above_rail=0.5)
    co = dict(voh=Level(v=2.62), vol=Level(v=0.5), voh_light=Level(below=0.1), vol_light=Level(v=0.1), hiz=True)
    pins = [Pin(q, "GPIO%d" % g, IO, "IOVDD", **dict(ci, **co)) for g, q in PINS.QFN.items()]
    pins += [Pin(n, "IOVDD", PWR) for n in (1, 11, 20, 30, 38, 45)] + [Pin(n, "DVDD", ANA) for n in (6, 23, 39)]
    pins += [Pin(44, "ADC_AVDD", PWR), Pin(53, "USB_OTP_VDD", PWR), Pin(54, "QSPI_IOVDD", PWR), Pin(46, "VREG_AVDD", ANA),
             Pin(47, "VREG_PGND", GND), Pin(48, "VREG_LX", ANA), Pin(49, "VREG_VIN", PWR), Pin(50, "VREG_FB", ANA),
             Pin(51, "USB_DM", ANA), Pin(52, "USB_DP", ANA), Pin(21, "XIN", ANA), Pin(22, "XOUT", ANA), Pin(24, "SWCLK", ANA),
             Pin(25, "SWDIO", ANA), Pin(26, "RUN", ANA), Pin(55, "QSPI_SD3", NC), Pin(56, "QSPI_SCLK", NC),
             Pin(57, "QSPI_SD0", NC), Pin(58, "QSPI_SD2", NC), Pin(59, "QSPI_SD1", NC), Pin(60, "QSPI_SS", ANA), Pin(61, "GND", GND)]
    v = dict(vmin=2.97, vmax=3.63, absmax=3.63, cite="RP2350 data sheet, electrical specifications")
    return PartType("RP2354A", sorted(pins, key=lambda p: int(p.num)), mpn="RP2354A", lcsc="C41378174",
                    footprint=LIB + ":RP2350A_QFN-60_7x7mm_P0.4mm_RPi",
                    supplies={"IOVDD": v, "ADC_AVDD": v, "USB_OTP_VDD": v, "QSPI_IOVDD": v,
                              "VREG_VIN": dict(vmin=2.7, vmax=5.5, absmax=5.5, cite="RP2350 data sheet")},
                    current={"IOVDD": 15.0, "VREG_VIN": 25.0}, provisional=False,
                    cite="rp2350-datasheet.pdf, QFN-60 pin table; GPiBridge, built", desc="controller, 2 MB flash inside")


# ---- the three transcribed RF chips
def _level(d):
    return None if d is None else Level(frac=d.get("frac"), below=d.get("below"), v=d.get("v"))


def from_json(key, ep, footprint=None):
    d = json.load(open(os.path.join(HERE, "parts", key + ".json")))
    spec = {n: g for g in d.get("logic", []) for n in g.get("pins", [])}
    pins = []
    for p in d["pins"]:
        g, kw = spec.get(p["name"]), {}
        if g:
            kw = {k: _level(g[k]) for k in ("vih", "vil", "voh", "vol") if g.get(k) is not None}
            kw.update({k: g[k] for k in ("abs_v", "above_rail", "clamp_ma") if g.get(k) is not None})
            if g.get("abs_v") is not None and g.get("above_rail") is None:
                kw["above_rail"] = 1e9
        pins.append(Pin(ep if p["num"] == "EP" else p["num"], p["name"], p["kind"], p.get("domain") or (g or {}).get("domain"), **kw))
    return PartType(d["value"], pins, mpn=d["mpn"], lcsc=d["lcsc"], footprint=footprint or d["package"]["kicad_footprint"],
                    supplies={k: dict(vmin=v["vmin"], vmax=v["vmax"], absmax=v.get("absmax") or 1e9, cite=v.get("cite"),
                                      ref=v.get("relative_to")) for k, v in d["supplies"].items()},
                    current={k: v.get("typ_ma") or 0 for k, v in d.get("current", {}).items()},
                    cite="gen/parts/%s.json" % key, provisional=False, desc=re.sub(r"\s+", " ", d.get("notes", ""))[:80])


def pe43711():
    return from_json("pe43711", "25", SW_FP)            # the same land as the switch: one footprint, one check


def ad8317():
    return from_json("ad8317", "9")


def max2871():
    return from_json("max2871", "33")
