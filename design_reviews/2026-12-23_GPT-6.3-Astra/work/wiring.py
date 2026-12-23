"""Independent named-net and value assertions for be219a8. No generator imports."""
from collections import Counter
from math import dist
import re
from physical import load, key, root

value, nets, parts, tracks, vias, zones = load()
seen = set()
G, D, R, S, B, K = "GND", "3V3_D", "3V3_RF", "3V3_S", "VBUS", "1V1"


def check(ref, *wanted):
    have = {k: "-" if n.startswith("unconnected-") else n for k, n in nets[ref].items()}
    if len(wanted) == 1 and isinstance(wanted[0], dict):
        expect = wanted[0]
    else:
        expect = {str(i): n for i, n in enumerate(wanted, 1)}
    assert have == expect, (ref, have, expect)
    assert ref not in seen
    seen.add(ref)
    assert set(nets[ref]) == {p["pin"] for p in parts[ref]["pads"] if p["pin"]}
    assert value[ref] == parts[ref]["value"]


def pair(ref, val, p, q):
    assert value[ref] == val, (ref, value[ref], val)
    check(ref, p, q)


def pad(ref, pin):
    return next(p for p in parts[ref]["pads"] if p["pin"] == str(pin))


def offset(ref, pin, dx, dy):
    p = parts[ref]
    assert dist(pad(ref, pin)["xy"], (p["x"]+dx, p["y"]+dy)) < 0.00001, (ref, pin)


def shunts(prefix, nums, val, rail):
    for k in nums:
        pair(prefix+str(k), val, rail, G)


check("U1", D, "RF_CLK", "RF_DAT", "ATT1_LE", "ATT2_LE", K, "SR_RD", "SYN_CLK",
      "SYN_DAT", "SYN_LE", D, "SYN_CE", "SYN_RFEN", "SYN_LD", "SYN_MUX", "SDA",
      "SCL", "SR_CLK_MCU", "SR_DAT", D, "XIN", "XOUT", K, "SWCLK", "SWDIO", "-",
      "SR_LATCH_MCU", "SR_OE_N", "LED_DAT", D, "SYN_PWR_EN", "FL_MISO", "FL_CS_N",
      "FL_SCK", "FL_MOSI", "TRIG_IN", "TRIG_OUT", D, K, "BTN_PORT", "BTN_STATE", "-", "-",
      D, D, "VREG_AVDD", G, "VREG_LX", D, K, "USB_DM", "USB_DP", D, D, "-", "-", "-", "-",
      "-", "QSPI_SS", G)
for i, rail in enumerate((D, R, S), 2):
    check(f"U{i}", B, G, B if i < 4 else "SYN_PWR_EN", "-", rail)
    pair(f"C{i}1", "1u", B, G)
    pair(f"C{i}2", "10u", rail, G)
pair("R907", "100k", "SYN_PWR_EN", G)
for i, rail in enumerate((B, D, R, S, G), 1):
    check(f"TP{i}", rail)
check("J51", dict(A1=G, B12=G, A4=B, B9=B, A5="CC1", B5="CC2", B8="-", A8="-",
                  A6="USB_CP", B6="USB_CP", A7="USB_CM", B7="USB_CM", A9=B, B4=B,
                  A12=G, B1=G, SH=G))
assert [pad("J51", i)["xy"][1] for i in "A1 A4 B8 A5 B7 A6 A7 B6 A8 B5 B4 B1".split()] == [
    40.75, 41.55, 42.25, 42.75, 43.25, 43.75, 44.25, 44.75, 45.25, 45.75, 46.45, 47.25]
check("D51", "USB_CP", G, "USB_CM", "USB_CM", B, "USB_CP")
pair("R905", "5k1", "CC1", G)
pair("R906", "5k1", "CC2", G)
pair("C906", "4u7", B, G)
check("J52", {"1": "SWCLK", "2": G, "3": "SWDIO", "MP": G})
check("Y1", "XIN", G, "XO_12", G)
pair("L1", "3u3", K, "VREG_LX")
pair("R11", "33R", D, "VREG_AVDD")
pair("R12", "1k", "XOUT", "XO_12")
for ref, rail in enumerate(("VREG_AVDD", D, K), 11):
    pair(f"C{ref}", "4u7", rail, G)
shunts("C", range(14, 17), "100n", K)
shunts("C", range(60, 69), "100n", D)
pair("C17", "15p", "XIN", G)
pair("C18", "15p", "XO_12", G)
pair("R13", "27R", "USB_DP", "USB_CP")
pair("R14", "27R", "USB_DM", "USB_CM")
pair("R15", "1k", "QSPI_SS", "BOOT")
for i, node in enumerate(("BTN_PORT", "BTN_STATE", "BOOT"), 1):
    check(f"SW{i}", node, G)
check("U94", "FL_CS_N", "FL_MISO", D, G, "FL_MOSI", "FL_SCK", D, D)
pair("R943", "10k", D, "FL_CS_N")
pair("C943", "100n", D, G)
check("U5", "TRIG_B", G, "TRIG_OUT", "TRIG_Y", D, "TRIG_IN")
pair("R901", "1k", "TRIG_J", "TRIG_B")
pair("R902", "10k", "TRIG_J", G)
pair("R903", "10k", "TRIG_OUT", G)
pair("R904", "49R9 0.1%", "TRIG_Y", "TRIG_O")
pair("C905", "100n", D, G)
for i, node in enumerate(("TRIG_J", "TRIG_O"), 41):
    check(f"J{i}", node, G)
    check(f"D{i}", node, G)

check("D100", "VLED", B)
pair("R704", "100R", "LED_DAT", "LED_IN")
pair("C1000", "4u7", "VLED", G)
for i in range(1, 24):
    check(f"D{100+i}", f"LED_{i}" if i < 23 else "-", G,
          f"LED_{i-1}" if i > 1 else "LED_IN", "VLED")
    pair(f"C{1000+i}", "100n", "VLED", G)
    sign = 1 if i < 9 else -1
    offset(f"D{100+i}", 1, sign*.915, sign*.55)
    offset(f"D{100+i}", 3, -sign*.915, -sign*.55)

def socket(i, node):
    check(f"J{i}", node, G)
    if i < 40:
        pair(f"C12{i:02d}", "10n 50V", node, node.replace("J", "P"))


for j in range(1, 9):
    socket(j, f"BJ{j}")
    check(f"D{j}", f"BP{j}", G)
for i in range(1, 5):
    socket(i+10, f"IJ{i}")
    socket(i*2+19, f"XJ{i}A")
    socket(i*2+20, f"XJ{i}B")
socket(31, "AJ1")
socket(32, "AJ4")
for ref in sorted([r for r in nets if value[r] == "SMA"], key=key):
    k = int(ref[1:])
    x, y = parts[ref]["x"], parts[ref]["y"]
    assert (x == -100 if k >= 41 else y == (0 if k <= 8 else 74))
    dx, dy = (1, 0) if k >= 41 else (0, 1 if k <= 8 else -1)
    offset(ref, 1, 2.125*dx, 2.125*dy)
    lands = parts[ref]["pads"]
    for pin in ("1", "2"):
        pads = [p for p in lands if p["pin"] == pin]
        assert len(pads) == (1 if pin == "1" else 4)
        assert all(sorted(p["size"]) == [1.5, 4.25 if pin == "1" else 3.95] for p in pads)
        assert sum("F.Cu" in p["layers"] for p in pads) == (1 if pin == "1" else 2)
    for side in (-1, 1):
        point = (x+dx*2.275+side*dy*2.77, y+dy*2.275+side*dx*2.77)
        assert sorted(p["layers"][0] for p in pads if dist(point,p["xy"]) < 1e-5) == ["B.Cu","F.Cu"]

check("U91", *(f"DC_B{i}" for i in range(1,9)), G, "REF_91", G, G, G, "SCL", "SDA", R)
check("U92", *(f"DC_I{i}" for i in range(1,5)), "DET_METER", "DET_SOURCE",
      "V_SYN", "V_USB", G, "REF_92", G, R, G, "SCL", "SDA", R)
for k, count, part, idx in (("B", 8, 91, 0), ("I", 4, 92, 10)):
    pair(f"C{part}1", "100n", R, G)
    pair(f"C{part}2", "1u", f"REF_{part}", G)
    for j in range(1, count+1):
        node, n = f"DC_{k}{j}", f"8{idx+j:02d}"
        pair(f"R{n}1", "1M", f"{k}J{j}", node)
        pair(f"R{n}2", "100k", f"REF_{part}", node)
        pair(f"R{n}3", "100k", node, G)
        pair(f"C{n}1", "100n", node, G)
check("U93", "SCL", G, "-", "SDA", R, "SDA", G)
pair("C931", "100n", R, G)
pair("R931", "4k7", R, "SCL")
pair("R932", "4k7", R, "SDA")
for n, rail, tap, low in ((94, S, "V_SYN", "100k"), (95, B, "V_USB", "49k9")):
    pair(f"R{n}1", "100k", rail, tap)
    pair(f"R{n}2", low, tap, G)
    pair(f"C{n}1", "100n", tap, G)

for n, a, b in ((61, "LINK1", "LINKM"), (62, "LINKM", "LINK4")):
    latch = f"ATT{n-60}_LE"
    check(f"U{n}", G,R,R,G,a, *([G]*8), b,G,latch,"RF_CLK","RF_DAT", *([G]*7))
    pair(f"R{n}1","10k",latch,G)
    pair(f"C{n}1","100n",R,G)
    pair(f"C{n}2","100p",R,G)
for n, rf, out in ((63, "METER", "DET_METER"), (64, "REFL", "DET_SOURCE")):
    check(f"U{n}", rf+"_IN", G, rf+"_CLPF", rf+"_OUT", rf+"_OUT", rf+"_TADJ", R, rf+"_LO", G)
    pair(f"R{n}1","82R5",rf,G)
    pair(f"R{n}2","93R1",rf,rf+"_PAD")
    pair(f"R{n}3","33R",rf+"_PAD",G)
    pair(f"R{n}4","510R",rf+"_TADJ",G)
    pair(f"R{n}5","1k",rf+"_OUT",out)
    pair(f"C{n}1","47n",rf+"_PAD",rf+"_IN")
    pair(f"C{n}2","47n",rf+"_LO",G)
    pair(f"C{n}3","1n",rf+"_CLPF",G)
    pair(f"C{n}4","100n",R,G)
    pair(f"C{n}5","100p",R,G)
    pair(f"C{n}6","10n",out,G)
check("U65", "SYN_CLK_R", "SYN_DAT_R", "SYN_LE_R", "SYN_CE_R", "-", S, "CP", G, G, S, G,
      "RFA_P", "RFA_N", S, S, S, S, G, "NF", "TUNE", G, "RSET", "BF", "VREG",
      "SYN_LD_R", "SYN_RFEN_R", G, S, "REFIN", "SYN_MUX_R", G, S, G)
check("Y2", S, G, "XO", S)
for i, name in enumerate("CLK DAT LE CE RFEN LD MUX".split(), 671):
    pair(f"R{i}", "1k", "SYN_"+name, "SYN_"+name+"_R")
shunts("C", [*range(651,657),664], "100n", S)
pair("C657","10u",S,G)
for i, node in enumerate(["NF", "BF", "VREG"],658):
    pair(f"C{i}", "1u", node,G)
for i, (v, p, q) in enumerate([
        ("10k","SYN_CE_R",G),("10k","SYN_RFEN_R",G),("5k1","RSET",G),
        ("820R","CP","LF"),("2k","CP","TUNE"),("33R","XO","XO_R"),
        ("49R9 0.1%",S,"RFA_P"),("49R9 0.1%",S,"RFA_N"),("49R9 0.1%","SRC_B",G),
        ("16R5","SRC_A","SRC_STAR"),("16R5","SRC_STAR","SOURCE"),("16R5","SRC_STAR","REFL")],651):
    pair(f"R{i}",v,p,q)
for i,v,p,q in [(661,"330p","CP",G),(662,"6n8","LF",G),(663,"150p","TUNE",G),
                (665,"100n","XO_R","REFIN"),(666,"10n 50V","RFA_P","SRC_A"),(667,"10n 50V","RFA_N","SRC_B")]:
    pair(f"C{i}",v,p,q)

def controls(label):
    return [f"{label}_V{i}" for i in range(1,5)]


for i, pair_name in enumerate("P1:E1 P2:E2 P3:E3 P4:E4 P5:E5 P6:E6 P7:E7 P8:E8 X4:X3 T4:M4 T3:T2 M1:T1 X2:X1".split(),71):
    a, b = pair_name.split(":")
    q0, *rest = controls(a)+controls(b)
    check(f"U{i}", *rest, G, "SR_RD" if i == 83 else f"SR_{i-70}", R,
          "SR_CLK","SR_LATCH","SR_OE_N","SR_DAT" if i == 71 else f"SR_{i-71}",q0,R,G)
    pair(f"C{i}1","100n",R,G)
    if i <= 78 or i == 81:
        offset(f"U{i}", 1, -1.6875, .25)
    else:
        offset(f"U{i}", 1, -.25, -1.6875)
pair("R701","4k7",R,"SR_OE_N")
for i, node in enumerate(("SR_CLK","SR_LATCH"),702):
    pair(f"R{i}","33R",node+"_MCU",node)


def sp8t(i, name, common, throws):
    t = throws.split()
    print(name, f"U{i}", common, " ".join(t))
    check(f"U{i}", G, t[1], G, t[2], G, t[3], G, R, *controls(name),
          t[4],G,t[5],G,t[6],G,t[7],G,G,common,G,t[0],G)
    pair(f"C{i}1","100n",R,G)
    pair(f"C{i}2","100p",R,G)
    check(f"RN{i}", *reversed(controls(name)), G,G,G,R)
    assert value[f"RN{i}"] == "4x10k"
    for k, (suffix, val) in enumerate((("_LOAD","49R9 0.1%"),("_R100","100R 0.1%"),("_R25","24R9 0.1%")),1):
        if name+suffix in t:
            pair(f"R{i}{k}", val, name+suffix, G)


for i in range(1,5):
    end = 1 if i < 3 else 8
    xt = f"T{i}_X{i}"
    sp8t(10+i,f"T{i}", f"TM{i}" if i in (1,4) else f"IP{i}",
         " ".join(xt if j == end else f"T{i}_P{j}" for j in range(8,0,-1)))
    sp8t(20+i,f"X{i}",xt, (f"X{i}_LOAD - - X{i}_P1 XP{i}B GND XP{i}A X{i}_R100" if i < 3 else
                          f"X{i}_LOAD XP{i}A GND XP{i}B X{i}_P8 - - X{i}_R100"))
sp8t(31,"M1","TM1","METER - AP1 GND IP1 GND LINK1 M1_LOAD")
sp8t(34,"M4","TM4","M4_LOAD LINK4 GND IP4 GND AP4 - SOURCE")
for j in range(1,9):
    a, b = "X" if j == 1 else "T", "X" if j == 8 else "T"
    sp8t(40+j,f"P{j}",f"EP{j}",f"P{j}_LOAD {a}1_P{j} GND {a}2_P{j} {b}3_P{j} - {b}4_P{j} -")
    odd = (j-1)//2*2+1
    thru = f"THRU{odd}{odd+1}"
    sp8t(50+j,f"E{j}",f"EP{j}",(f"E{j}_LOAD {thru} GND - BP{j} - E{j}_R25 E{j}_R100" if j%2 else
                                f"E{j}_LOAD E{j}_R25 GND BP{j} - - {thru} E{j}_R100"))
for ref in seen:
    if value[ref] in ("PE42482", "PE43711"):
        i = int(ref[1:])
        vector = ((1.9,1.25) if i < 20 or 51 <= i <= 58 else (1.25,-1.9) if i in (21,22)
                  else (-1.25,1.9) if i in (23,24) else (-1.9,-1.25))
        offset(ref,1,*vector)
        offset(ref,13,*[-a for a in vector])
assert seen == set(value) == set(nets), set(value)-seen
print("Checked",len(seen),"refs,",sum(map(len,nets.values())),"pin nets; 24 edge geometries; all 28 QFN24, 13 BQ and 23 LED pin-1 offsets")
print("Passives with value assertions",sum(bool(re.match("[RCL]",r)) for r in seen))
for rail in (B,"VLED",D,R,S,K,"VREG_AVDD"):
    print(rail,Counter(value[r] for r,pp in nets.items() if r.startswith("C") and rail in pp.values() and G in pp.values()))
tables = (root/"firmware/src/board_tables.c").read_text()
codes = [int(x,16) for x in re.search(r"switch_code\[9\] = \{([^}]+)",tables)[1].split(",")]
assert codes == [8,0,4,2,6,1,5,3,7]
print("Generated V4:1 in OFF, RF1..8 order", *(format(k,"04b") for k in codes))
