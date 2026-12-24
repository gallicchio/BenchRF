"""emuboard.py: the emulated board with the interface of firmware/test/simboard.py, so that the tests written for the host's simulator run
on the program that was compiled for the chip. Time here is the board's own: `seconds` are seconds of the board.

    install()           # from now on `from simboard import Board` gives this one"""
import ctypes as ct
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import netlist as NL                                                    # noqa: E402
from emu import Emu, Stopped                                            # noqa: E402

BREACH = ("undefined", "direct", "held", "timing", "synth", "reference")
BENIGN = {"adc", "setup"}                                               # findings that are about the design, not about something the firmware did


# found once, reported, and no reason for a test to fail: the LEDs have 5 V about 1 ms before the controller has 3.3 V to drive their line
# done; and the synthesizer's MUX pin is in its third state until the firmware reads register 6 through it
KNOWN = ("D101 pin 3 (LED_IN): nothing drives this input", "U1 pin 15 (SYN_MUX): nothing drives this input")


class Ended:
    """What stands for the simulator's process in the tests that look at how it ends."""
    def __init__(self, board):
        self.board, self.stdout = board, self

    def readline(self):
        self.board.run(0.2)
        s = self.board.state()
        return json.dumps({"event": self.board.ended or "still running", "oe": int(s["oe"]), "synth_rail": round(s["synth"]["rail"], 2)}) + "\n"

    def wait(self, _=None):
        self.board.run(0.1)
        return {"bootloader": 0, "power lost": 3}.get(self.board.ended)

    def poll(self):
        return None if not self.board.ended else self.wait()


class Board(Emu):
    netlist = None                                                      # a test sets this to run on a wiring with a fault

    def __init__(self, *options, sim=None):
        o, faults, flash = list(options), [], None
        while o:
            k = o.pop(0)
            if k == "--fault":
                faults.append(o.pop(0))
            elif k == "--flash":
                flash = o.pop(0)
            elif k == "--serial":
                o.pop(0)
        self.laters, self.ended, self.p, self.i2c_planted, self.rf_was_dead, self.asked = [], None, Ended(self), False, False, False
        super().__init__(self.netlist() if self.netlist else None, flash=flash, start=False)
        for f in faults:
            self.side(f)
        CLOCK.board = self
        self.boot()
        self.lib.emu_usb_refuse(1)                                      # the PC takes no more than its buffer holds until a test reads it

    def send(self, line):
        super().send(line)
        self.asked = "?" in line

    def ask(self, line, seconds=120):                                   # of the board's time: 512 files take the flash 50 s
        self.send(line)
        self.asked = False
        return self.line(seconds)

    def run(self, seconds):
        end = self.us + seconds * 1e6
        while self.laters and self.laters[0][0] <= end:
            at, what = self.laters.pop(0)
            if at > self.us:
                self.step((at - self.us) / 1e6)
            self.side(what)
        if end > self.us:
            self.step((end - self.us) / 1e6)

    def step(self, seconds):
        if self.ended:
            self.lib.emu_run(0)
            return
        try:
            super().run(seconds)
        except Stopped as e:
            if "boot ROM" not in str(e):
                raise
            self.ended = "bootloader"
        if self.volts("VBUS") < 1 and self.lib.emu_usb_state() == 0 and self.us > 1e5:
            self.ended = "power lost"

    def more(self):
        n = super().more()
        if not n and self.ended:
            raise EOFError
        return n

    # ---- as simboard.py has them
    def block(self, line):
        self.send(line)
        assert self.bytes(1) == b"#"
        n = int(self.bytes(int(self.bytes(1))))
        data = self.bytes(n)
        assert self.line() == ""
        return data.decode()

    def errors(self):
        out = []
        while True:
            e = self.ask(":SYSTem:ERRor?")
            if e.startswith("0,"):
                return out
            out.append((int(e.split(",")[0]), e))

    def do(self, line):
        self.send(line)
        e = self.errors()
        assert not e, "%s: %s" % (line, e)

    def fails(self, line):
        self.send(line)
        n = self.ask(":SYSTem:ERRor:COUNt?")
        assert n == "1", "%s: %s, %s" % (line, n, self.errors())
        return self.errors()[0][0]

    def trace(self, jack):
        return Emu.trace(self, jack).split(" > ")[1]

    def met(self, jack):
        return set(self.side("met")[jack])

    def state(self):
        return self.side("state")

    def breaches(self):
        return {k: v for k, v in self.state()["breaches"].items() if v}

    # ---- the side channel
    def side(self, line):
        v = line.split()
        out = getattr(self, "_" + v[0])(*v[1:])
        return out if isinstance(out, dict) else {}

    def _state(self):
        if self.asked:                                                  # a query whose reply nobody has taken yet
            self.asked = False
            self.until(self.lib.emu_usb_got, 2, 0.01)
            n = -1
            while n < (n := self.lib.emu_usb_got()) < 4096:
                self.run(0.05)
        if self.lib.emu_usb_got() >= 4096:                              # the host's buffer is full and nobody reads: the simulator answers when the command is over
            self.run(3)                                                 # it gives up after 2 s
        v, oe = self.levels(), self.lib.emu_oe()
        b = (ct.c_int * 6)()
        self.lib.emu_breaches(b, 0)
        br = dict(zip(BREACH, b))
        other = [f for f in self.findings() if len(f) == 4 and f[0] not in BENIGN and f[1] not in KNOWN and not (self.rf_was_dead and "SR_RD" in f[1])]
        br["timing"] += sum(f[0] == "timing" for f in other)
        br["flash"] = sum(f[0] == "flash" for f in other)
        br["what"] = not self.i2c_planted and [f[1:3] for f in other if f[0] in ("timing", "flash", "switch", "synthesizer")]
        br["other"] = [f for f in other if f[0] not in ("timing", "flash", "switch", "synthesizer")]
        if self.i2c_planted:                                            # after an address that nobody answers the bus is freed by hand: README.md
            br["timing"] -= sum(f[0] == "timing" and "I2C" in f[1] for f in other)
        led = (ct.c_uint32 * 64).in_dll(self.lib, "led_seen")
        return {"us": self.us, "oe": bool(oe), "switches": self.switches(), "att": [v["att1"], v["att2"]],
                "synth": {"rail": v["rail"], "hz": v["hz"], "dbm": v["dbm"]}, "meter_dbm": v["meter_dbm"], "refl_dbm": v["refl_dbm"], "over_us_max": v["over_us_max"],
                "breaches": br, "poll_gap_us": self.variable("chip_fed_gap", ct.c_uint64).value / 12000, "latches": self.variable("sw_latches", ct.c_long).value,
                "trig_out": self.variable("trig_out", ct.c_long).value, "led_frames": self.variable("led_frames", ct.c_long).value,
                "flash_ops": self.variable("flash_ops", ct.c_long).value, "leds": list(led)[:len(self.nl.of(NL.LED))]}

    def _trace(self, jack):
        return {"trace": Emu.trace(self, jack)}

    def _met(self):
        v = (ct.c_uint32 * 22)()
        self.lib.emu_met(v, 0)
        name = [self.lib.emu_jack_name(k).decode() for k in range(22)] + ["METER", "SOURCE"]
        return {name[j]: [name[k] for k in range(24) if v[j] >> k & 1] for j in range(22)}

    def _dc(self, jack, v):
        self.lib.emu_jack(self.jack(jack), *((0.0, 0.0) if v == "open" else (float(v), 50.0)))

    def _rf(self, jack, dbm, mhz=0):
        self.lib.emu_rf(self.jack(jack), float("-inf") if dbm == "off" else float(dbm), float(mhz) * 1e6)

    def _temp(self, c):
        self.variable("board_temp", ct.c_double).value = float(c)

    def sw(self, name):
        return next(k for k in range(26) if self.lib.emu_switch_name(k).decode() == name)

    def _stuck_switch(self, name, throw):
        (ct.c_int * 26).in_dll(self.lib, "plant_stuck")[self.sw(name)] = -1 if throw == "off" else int(throw)
        self.lib.sw_again()
        self.lib.rf_due(None)

    def _stuck(self, which, *a):
        self.variable(which).value = -1 if a[0] == "off" else int(a[0]) * 8 + int(a[1])
        if a[0] != "off":
            self.variable(which + "_level").value = int(a[2])

    def _stuck_shift(self, *a):
        self._stuck("plant_shift", *a)

    def _stuck_output(self, *a):
        self._stuck("plant_out", *a)
        self.lib.hc_again()

    def _standard(self, name, throw, ohms):
        self.lib.emu_standard(self.sw(name), int(throw), -1.0 if ohms == "off" else float(ohms))

    def _i2c_dead(self, addr):
        self.i2c_planted = True
        dead = (ct.c_bool * 128).in_dll(self.lib, "plant_i2c_dead")
        for k in range(128):
            dead[k] = addr != "off" and (k == int(addr, 0) or dead[k])

    def ldo(self, index, dead):
        self.variable("plant_ldo_dead").value = index if int(dead) else -1
        self.lib.ldo_again(index)
        if not int(dead) and self.us > 1e5:
            self.run(0.06)                                              # the simulator's rail is there at once; a regulator takes 1 ms, and an
                                                                        # empty jack 11 ms (1.1 M and its 10 nF) time and again to come to 1.25 V

    def _rail_dead(self, on):
        self.ldo(2, on)

    def _rf_rail_dead(self, on):
        self.rf_was_dead = self.i2c_planted = True                      # the registers, the ADCs and the pull-ups are on it: SR_RD hangs, the bus is dead
        self.ldo(1, on)

    def _rf_rail_gap(self):
        """Gone and back at once: the regulator starts again from nothing."""
        self.rf_was_dead = self.i2c_planted = True
        self.lib.ldo_again(1)

    def _synth_dead(self, on):
        self.variable("plant_synth_dead").value = int(on)
        self.lib.synth_again()

    def _number_dead(self, on):
        self.variable("plant_number_dead").value = int(on)

    def _unlock(self, on):
        self.variable("plant_unlock").value = int(on)
        self.lib.synth_again()

    def _flicker(self, us):
        self.variable("plant_flicker", ct.c_double).value = float(us)
        self.lib.synth_again()

    def _source_level(self, db):
        self.lib.emu_model(3, float(db), 0, 0)

    def _model(self, a, b, c):
        self.lib.emu_model(0, float(a), float(b), float(c))

    def _lengths(self, mm, seed):
        self.lib.emu_model(1, float(mm), float(seed), 0)

    def _mismatch(self, a, b, seed):
        self.lib.emu_model(2, float(a), float(b), float(seed))

    def _over(self, dbm):
        self.lib.emu_model(4, float(dbm), 0, 0)

    def _pair(self, *a):
        self.lib.emu_pair(*((0, 0, 0, 0, 0.0) if a[0] == "off" else (self.sw(a[0]), int(a[1]), self.sw(a[2]), int(a[3]), float(a[4]))))

    def _flash_dead(self, on):
        self.variable("plant_flash_dead").value = int(on)

    def _flash_die(self, n):
        self.variable("plant_flash_die").value = int(n)

    def _flash_spoil(self, at):
        ct.cast(self.lib.board_flash(), ct.POINTER(ct.c_ubyte))[int(at, 0)] ^= 0x10

    def _tap(self, jack, frac):
        """The resistor from the tap to the reference is this much more than it should be."""
        k = self.jack(jack)
        j = self.nl.of(NL.JACK)[k]
        net = self.nl.pins[j]["1"]
        for a, b, _ in self.res:
            if net in (a, b) and "DC_" in a + b:
                tap = b if a == net else a
        for i, (a, b, x) in enumerate(self.res):
            if tap in (a, b) and "REF_" in a + b:
                self.lib.emu_res_set(i, x * (1 + (0 if frac == "off" else float(frac))))

    def _advance(self, s):
        self.run(float(s))

    def _later(self, ms, *what):
        self.laters.append((self.us + float(ms) * 1000, " ".join(what)))
        self.laters.sort()

    def _trigger(self, n):
        for _ in range(int(n)):
            self.lib.emu_jack(22, 3.3, 50.0)
            self.step(5e-6)
            self.lib.emu_jack(22, 0.0, 50.0)
            self.step(5e-6)

    def _button(self, which, on):
        self.lib.emu_button(int(which == "state"), int(on), 3)

    def _clear(self):
        b = (ct.c_int * 6)()
        self.lib.emu_breaches(b, 1)
        self.lib.emu_findings_clear()
        self.lib.emu_met((ct.c_uint32 * 22)(), 1)
        self.variable("sw_latches", ct.c_long).value = self.variable("trig_out", ct.c_long).value = 0
        self.variable("chip_fed_gap", ct.c_uint64).value = 0
        self.lib.emu_model(4, ct.c_double.in_dll(self.lib, "S_over_dbm").value, 0, 0)


class Clock:
    """time.monotonic() for the tests that measure how long the board takes: its own time."""
    board = None

    def __getattr__(self, name):
        import time
        return getattr(time, name)

    def monotonic(self):
        return self.board.us / 1e6


CLOCK = Clock()


def install():
    import types
    m = types.ModuleType("simboard")
    m.Board, m.SIM = Board, "firmware/emu"
    sys.modules["simboard"] = m
