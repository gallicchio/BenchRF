"""Faults in the netlist: swapped pins, opens, shorts, wrong values, one at a time. A tour of the board has to notice each, at the place and in the
way that is written beside it, and has to have nothing to say of the board as it is. So each of the emulator's detectors is proved once."""
import ctypes as ct

import netlist as NL
import pytest
from emu import Stopped
from emuboard import KNOWN, Board


def tour(plant):
    """Everything that is wrong with the board: what the wiring shows, what the parts say of their pins, what the firmware says, and what is
    not as it was asked for."""
    n = NL.Netlist()
    plant(n)

    class Planted(Board):
        netlist = staticmethod(lambda: n)
        last = None

        def boot(self):
            Planted.last = self
            super().boot()

    said = []
    try:
        b = Planted()
        said += look(b)
    except Stopped as e:
        b = Planted.last
        said.append("stopped: %s" % e)
    return said + ["%s: %s" % f[:2] for f in b.findings() if f[0] != "adc" and not any(k in f[1] for k in KNOWN)]


def look(b):
    said = []

    def error(what):
        e = b.ask(":SYSTem:ERRor?", 3)
        if not e.startswith("0,"):
            said.append("%s: %s" % (what, e))

    def do(line):
        b.send(line)
        error(line)

    def check(what, got, good):
        if not good:
            said.append("%s: %s" % (what, got))

    def number(query, low, high):
        try:
            got = b.ask(query, 3)
            check(query, got, low <= float(got.split(",")[0]) <= high)
        except (TimeoutError, ValueError) as e:
            said.append("%s: %s" % (query, str(e)[:60]))
            b.run(0.5)
            b.more()
            b.rx = b""
        error(query)
    error("the start")
    for i in range(1, 5):
        for p in range(1, 9):
            b.send(":ROUTe %d,B%d" % (i, p))
            error("route %d to B%d" % (i, p))
            check("route %d to B%d" % (i, p), b.trace("I%d" % i), b.trace("I%d" % i) == "B%d" % p)
            b.send(":ROUTe %d,NONE" % i)
    do(":LINK 1,3,6.25")
    v = b.levels()
    check("the link's attenuators", (v["att1"], v["att2"]), (v["att1"], v["att2"]) == (6.25, 0) and b.trace("B1") == "B3")
    do("*RST")
    do(":SOURce:FREQuency 1GHZ")
    do(":SOURce:PORT 6")
    do(":SOURce:STATe ON")
    v = b.levels()
    check("the source", v["hz"], abs(v["hz"] - 1e9) < 1e4)
    do("*RST")
    for j in ("B1", "I1"):
        number(":MEASure:VOLTage? " + j, 1.1, 1.4)
    b.lib.emu_jack(b.jack("B1"), 2.0, 50.0)
    b.run(0.2)
    number(":MEASure:VOLTage? B1", 1.9, 2.1)
    b.lib.emu_jack(b.jack("B1"), 0.0, 0.0)
    b.run(1)                                                            # the sensor's first conversion takes a second
    number(":TEMPerature?", 23, 24)
    number(":SYSTem:VOLTage?", 4.9, 5.1)
    do(":COEFFicient:CREATE A,B")
    do(":COEFFicient:ADD 1,0.5,0.25")
    do(":COEFFicient:FINish")
    number(":COEFFicient:NUMber? A,B", 1, 1)
    do(":LIST:ADD 1,B1")
    do(":LIST:ADD 1,B2")
    do(":LIST:SOURce TRIGger")
    do(":LIST:STARt")
    out = b.variable("trig_out", ct.c_long)
    was = out.value
    b.lib.emu_jack(22, 3.3, 50.0)
    b.run(1e-3)
    b.lib.emu_jack(22, 0.0, 50.0)
    b.run(1e-3)
    check("a trigger", b.trace("I1"), b.trace("I1") == "B2")
    check("TRIG OUT", out.value - was, out.value - was == 1)
    do("*RST")
    lit = b.side("state")["leds"]
    check("the LEDs", lit, any(lit) and b.variable("led_frames", ct.c_long).value > 0)
    for k in (0, 1):                                                    # PORT chooses port 1, STATE connects it
        b.lib.emu_button(k, 1, 3)
        b.run(0.1)
        b.lib.emu_button(k, 0, 3)
        b.run(0.1)
    check("the buttons", b.ask(":ROUTe?", 3), b.trace("I1") == "B1")
    return said


FAULTS = {
    # ---- the controller's pins
    "SR_CLK and SR_LATCH": (lambda n: n.swap("U1.18", "U1.27"), "the shift registers do not read back"),
    "SR_DAT and SR_CLK": (lambda n: n.swap("U1.19", "U1.18"), "the shift registers do not read back"),
    "SDA and SCL": (lambda n: n.swap("U1.16", "U1.17"), "nothing answers on the RF side"),
    "D+ and D-": (lambda n: n.swap("U1.51", "U1.52"), "D+ and D- are swapped"),
    "D+ open": (lambda n: n.open("U1.52"), "the host sees no pull-up"),
    "D- open": (lambda n: n.open("U1.51"), "the data lines do not get through"),
    "the crystal open": (lambda n: n.open("Y1.1"), "stopped"),
    "RF_CLK and RF_DAT": (lambda n: n.swap("U1.2", "U1.3"), "the link's attenuators"),
    "SYN_CE and SYN_RFEN": (lambda n: n.swap("U1.12", "U1.13"), "the source"),
    "SYN_LD and SYN_MUX": (lambda n: n.swap("U1.14", "U1.15"), "the source"),
    # ---- the registers and the switches
    "a register's outputs' enable open": (lambda n: n.open("U75.13"), "U75 pin 13 (open at U75.13): nothing drives"),
    "no pull-up at SR_OE_N": (lambda n: n.remove("R701"), "which its data sheet does not define"),
    "the chain open": (lambda n: n.open("U75.14"), "the shift registers do not read back"),
    "a register always reset": (lambda n: n.move("U75.10", "GND"), "the shift registers do not read back"),
    "SR_CLK on SR_DAT": (lambda n: n.short("SR_CLK", "SR_DAT"), "the shift registers do not read back"),
    "SYN_CLK on SYN_DAT": (lambda n: n.short("SYN_CLK", "SYN_DAT"), "two drivers"),
    "two outputs of a register": (lambda n: n.short("P2_V1", "P2_V2"), "net P2_V1 is driven to"),
    "V1 and V2 of a switch": (lambda n: n.swap("U72.1", "U72.15"), "to B2: "),
    "V1 of a switch open": (lambda n: n.open("U72.15"), "to B2: "),
    "two throws of a switch": (lambda n: n.swap("U41.2", "U41.6"), "in the firmware's tables"),
    # ---- I2C
    "SDA and SCL at one ADC": (lambda n: n.swap("U92.14", "U92.15"), "an ADC does not answer"),
    "both ADCs at one address": (lambda n: n.move("U92.12", "GND"), "an ADC does not answer"),
    "no pull-up at SDA": (lambda n: n.remove("R932"), "SDA): nothing drives"),
    "an amplifier's inputs": (lambda n: n.swap("U96.2", "U96.3"), ":MEASure:VOLTage? B1"),
    "a tap of 10 k": (lambda n: n.change("R8011", "10k"), ":MEASure:VOLTage? B1"),
    # ---- supplies
    "the RF side's regulator not enabled": (lambda n: n.open("U3.3"), "nothing answers on the RF side"),
    "the source's regulator not enabled": (lambda n: n.open("U4.3"), "SOURce:STATe ON"),
    "3V3_RF to ground": (lambda n: n.short("3V3_RF", "GND"), "3V3_RF is shorted to GND|shorted"),
    "5 V on 3.3 V": (lambda n: n.short("5V_REG", "3V3_D"), "shorted"),
    "no 5.1 k at CC1": (lambda n: n.remove("R905"), "gives no VBUS"),
    "56 k at CC1": (lambda n: n.change("R905", "56k"), "gives no VBUS"),
    # ---- the rest
    "LE of the attenuators": (lambda n: n.swap("U61.16", "U62.16"), "the link's attenuators"),
    "an attenuator's P/S low": (lambda n: n.move("U61.3", "GND"), "the link's attenuators"),
    "MISO and MOSI": (lambda n: n.swap("U94.2", "U94.5"), "COEFF|flash"),
    "the flash's chip select": (lambda n: n.open("U94.1"), "COEFF|flash"),
    "the synthesizer's clock and data": (lambda n: n.swap("U65.1", "U65.2"), "the source"),
    "the synthesizer's LE": (lambda n: n.open("U65.3"), "the source"),
    "the reference oscillator": (lambda n: n.open("Y2.3"), "SOURce:STATe ON"),
    "an LED turned round": (lambda n: n.swap("D103.1", "D103.3"), "LED"),
    "an LED's data open": (lambda n: n.open("D110.3"), "D110 pin 3"),
    "the trigger's two buffers": (lambda n: n.swap("U5.1", "U5.3"), "trigger|TRIG"),
    "the two buttons": (lambda n: n.swap("SW1.1", "SW2.1"), "the buttons"),
}


def test_the_board_as_it_is():
    assert tour(lambda n: n) == []


@pytest.mark.parametrize("name", FAULTS)
def test_a_planted_fault_is_seen(name):
    plant, sign = FAULTS[name]
    said = tour(plant)
    print("\n".join(said[:12]))
    assert any(s in x for x in said for s in sign.split("|")), said[:12]
