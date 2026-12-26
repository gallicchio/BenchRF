"""What the emulator found in the firmware on 2026-12-23. Each failed then, and has been put right since: firmware/test/test_drift.py has the same on
the simulated board. What is found next goes here first, as an expected failure (strict), until it is put right."""
import pytest
import netlist as NL
from emuboard import Board

TRIG_IN = 22


@pytest.mark.parametrize("us", [0, 300, 600])                          # after the regulator starts; 3.3 V are there after 950
def test_a_command_while_the_rf_rail_rises(us):
    """The TMP117 answers from 1.7 V, the ADCs from 2.7 V. In between, the rail counted as there and the ADCs' references were never started: 20 V off, without
    an error. The answer takes 80 ms: the jack comes to its 1.25 V no sooner."""
    b = Board("--fault", "rf_rail_dead 1")
    b.errors()
    b.side("advance 3")
    b.errors()
    b.variable("plant_ldo_dead").value = -1
    b.lib.ldo_again(1)
    b.run(us * 1e-6)
    b.send(":MEASure:VOLTage? B1")
    b.run(0.15)
    b.more()
    got, b.rx = b.rx.decode(), b""
    assert b.errors() or got and abs(float(got.split(",")[0]) - 1.25) < 2, got


@pytest.mark.parametrize("jack", ["B3", "I2"])
def test_a_cable_is_taken_off(jack):
    """From 0 to 1.25 V in some 40 ms, by 1.1 M and the 10 nF of the jack's coupling capacitor. On its way it is neither 0 V nor an empty jack: every time
    the connection was taken off, with error 101."""
    with Board() as b:
        b.lib.emu_jack(b.jack(jack), 0.0, 50.0)
        b.run(0.1)
        b.do(":ROUTe 2,B3")
        b.run(0.05)
        b.lib.emu_jack(b.jack(jack), 0.0, 0.0)                          # nothing on it
        b.run(0.2)
        assert b.errors() == [] and b.trace("I2") == "B3"


def test_the_first_reading_after_the_rail_was_away():
    """It waited for the taps, 5.8 ms, and not for the jack with its 11 ms time and again: 0.8 V low."""
    b = Board("--fault", "rf_rail_dead 1")
    b.errors()
    b.side("advance 3")
    b.errors()
    b.side("rf_rail_dead 0")
    assert abs(float(b.ask(":MEASure:VOLTage? B1").split(",")[0]) - 1.25) < 0.2


def test_a_trigger_during_a_step_is_counted_as_too_soon():
    """It was carried out as a step of its own right after the other, and not counted."""
    with Board() as b:
        for j in (1, 2, 3):
            b.do(":LIST:ADD 1,B%d" % j)
        b.do(":LIST:SOURce TRIGger")
        b.do(":LIST:REPeat 0")
        b.do(":LIST:STARt")
        b.run(0.01)
        for _ in range(2):                                              # 60 us apart: the step takes some 400
            b.lib.emu_jack(TRIG_IN, 3.3, 50.0)
            b.run(5e-6)
            b.lib.emu_jack(TRIG_IN, 0.0, 50.0)
            b.run(55e-6)
        b.run(0.01)
        assert b.ask(":LIST:STATe?") == "RUN,2,1,1"


def spans(wave, net, level):
    """How long a net was at this level, each time, in us."""
    t = [(at, v > 1.6) for at, n, v in wave if n == net]
    return [b[0] - a[0] for a, b in zip(t, t[1:]) if a[1] == level and b[1] != level]


def test_nobody_answers_and_the_bus_is_left_in_peace():
    """The SDK can return before the I2C block has made its STOP. The pins were taken from it then: an SCL pulse of 0.3 us, where 0.6 is the least."""
    with Board("--fault", "i2c_dead 0x48") as b:
        b.errors()
        b.watch("SCL", "SDA")
        b.wave()
        for _ in range(4):
            b.fails(":MEASure:VOLTage? B1")
        b.run(1.2)
        w = b.wave()
        high, low = spans(w, "SCL", True), spans(w, "SCL", False)
        assert len(high) > 20 and min(high) > 0.6 and min(low) > 1.3


def test_a_restart_in_the_middle_of_a_transfer():
    """Clocks only while a part holds SDA, and nine at the most: whoever was taking a byte would take them for ones. Then a START and a STOP."""
    held = free = 0
    with Board() as b:
        b.watch("SCL", "SDA")
        for k in range(12):
            b.send(":MEASure:VOLTage? B1")
            assert b.until(lambda: b.volts("SCL") < 1, 0.1, 2e-6)
            b.run((20 + 9.3 * k) * 1e-6)
            b.lib.chip_reset(1)
            b.run(5e-6)
            holds = b.volts("SDA") < 1
            b.wave()
            clocks, scl, sda, freed = 0, True, not holds, False
            b.run(0.1)                                                  # the program is there after 75 ms
            for _, net, v in b.wave():
                up = v > 1.6                                            # a net may be told twice at one level
                if net == "SCL":
                    clocks += scl and not up
                    scl = up
                else:
                    freed = scl and sda and not up                      # a START
                    sda = up
                if freed:
                    break
            assert freed and (1 <= clocks <= 9 if holds else clocks == 0), (k, holds, clocks)
            held, free = held + holds, free + (not holds)
            b.rx, b.asked = b"", False
            b.boot()
            assert b.errors() == [] and abs(float(b.ask(":MEASure:VOLTage? B1").split(",")[0]) - 1.25) < 0.1
    assert held and free, "every restart was at the same kind of moment"


class pulled_board(Board):
    """With something at the bus's wires that can pull them down: pull(SDA's ohms, SCL's)."""
    def __init__(self):
        nl = NL.Netlist()
        for w in ("SDA", "SCL"):
            nl.short(w, "GND", 1e9)
        res = nl.passive()[0]
        self.at = [next(k for k, r in enumerate(res) if r[2] == 1e9 and w in r[:2]) for w in ("SDA", "SCL")]
        self.netlist = lambda: nl
        super().__init__()
        self.run(1.5)                                                   # the temperature's first conversion takes a second

    def pull(self, *ohms):
        for k, x in zip(self.at, ohms):
            self.lib.emu_res_set(k, x)

    def reads(self):
        """A voltage of an empty jack from each ADC, and the temperature: all three parts on the bus. Whatever they said before is forgotten."""
        self.errors()
        for q, least, most in ((":MEASure:VOLTage? B1", 1.15, 1.35), (":MEASure:VOLTage? I2", 1.15, 1.35), (":TEMPerature?", 0, 60)):
            self.send(q)
            e = self.errors_after(q)
            assert not e, (q, e)
            assert least < self.value < most, (q, self.value)
        return True

    def errors_after(self, q):
        """A question that fails has no answer: ask for the count of errors behind it, and see how many lines come."""
        self.send(":SYSTem:ERRor:COUNt?")
        first = self.line(5)
        n = int(first) if first.isdigit() else 0
        if not n:
            self.value, n = float(first.split(",")[0]), int(self.line(5))
        self.asked = False
        return self.errors() if n else []


@pytest.mark.parametrize("k", range(4))
def test_a_start_without_its_stop(k):
    """Something at the wires makes a START and no STOP. The I2C block takes the bus for busy then, both wires high, and only its reset ends that. BenchPower's session saw it on
    a real RP2354A on 2026-12-25; here a block was only reset while it was at work or a wire was low, so that nothing on the bus had answered again."""
    with pulled_board() as b:
        assert b.reads()
        b.do(":ROUTe 2,B3")
        b.run(0.0137 * k)
        for ohms in ((1, 1e9), (1, 1), (1e9, 1), (1e9, 1e9)):           # SDA down, SCL down, SDA up, SCL up
            b.pull(*ohms)
            b.run(5e-6)
        if k % 2:
            b.send(":MEASure:VOLTage? B1")                              # this one may fail: it finds the block waiting. Else it is the firmware's own reading
        b.run(1.5)
        b.more()
        b.rx, b.asked = b"", False
        assert b.trace("I2") == "B3" and b.ask(":ROUTe? 2") == "B3"     # nobody has to know
        assert b.reads()


@pytest.mark.parametrize("ohms", [(1, 1e9), (1e9, 1), (1, 1)], ids=["SDA", "SCL", "both"])
def test_a_wire_was_held_low_for_a_while(ohms):
    """The recovery itself made a START without a STOP: it took the pins from a block that was running, and an input without a pin is low for the block (data sheet 9.4)."""
    with pulled_board() as b:
        assert b.reads()
        b.pull(*ohms)
        b.fails(":MEASure:VOLTage? B1")
        b.run(1.2)
        b.pull(1e9, 1e9)
        b.run(1.5)
        b.rx, b.asked = b"", False
        assert b.reads()


@pytest.mark.parametrize("wire", ["SDA", "SCL"])
@pytest.mark.parametrize("us", [3, 40, 2500])                           # a spike, a bit's length and a few, longer than the SDK is let wait
def test_something_at_a_wire_in_the_middle_of_a_transfer(wire, us):
    with pulled_board() as b:
        assert b.reads()
        for k in range(8):
            b.send(":MEASure:VOLTage? B1")
            assert b.until(lambda: b.volts("SCL") < 1, 0.1, 2e-6)
            b.run((3 + 17.3 * k) * 1e-6)
            b.pull(*((1, 1e9) if wire == "SDA" else (1e9, 1)))
            b.run(us * 1e-6)
            b.pull(1e9, 1e9)
            b.run(1.5)
            b.more()
            b.rx, b.asked = b"", False
            assert b.reads(), k
