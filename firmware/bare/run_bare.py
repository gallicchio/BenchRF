#!/usr/bin/env python3
"""Test BenchRF's program on a strange RP2350A board that runs benchrf-bare.uf2: some two minutes, and at the end the chip is in BOOTSEL.

    python3 run_bare.py [--out result.json]     the board is found by its USB name, "BenchRF bare test": needs pyserial, and leave to open the port
    python3 run_bare.py --emulated              a rehearsal on firmware/emu, with nothing connected

It sends nothing but text to that serial port. First of all it asks the chip whether any pin is touched, and if one is, it sends the chip to BOOTSEL and stops."""
import argparse
import glob
import json
import os
import sys
import time

NAME = "BenchRF bare test"
PINS = "PINS no_function=30 isolated=30 input_on=0 driven=0 sio_oe=00000000"


class Usb:
    """The real thing. Time is this computer's."""
    fault = True

    def __init__(self):
        self.port = None
        self.back(15)

    def now(self):
        return time.monotonic()

    def device(self):
        from serial.tools import list_ports
        return next((p.device for p in list_ports.comports() if p.product == NAME), None)

    def back(self, seconds):
        import serial
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            d = self.device()
            if d:
                try:
                    self.port = serial.Serial(d, 115200, timeout=0.2)
                    time.sleep(0.1)
                    self.port.reset_input_buffer()
                    return True
                except (serial.SerialException, OSError):       # udev has not given it its group yet
                    pass
            time.sleep(0.02)
        if not self.port:
            sys.exit("no serial port named %r that may be opened" % NAME)
        return False

    def reopen(self):
        self.port.close()
        time.sleep(0.3)
        return self.back(3)

    def send(self, line):
        self.port.write(line.encode() + b"\n")

    def read(self, n, seconds):
        out, end = b"", time.monotonic() + seconds
        while len(out) < n and time.monotonic() < end:
            out += self.port.read(n - len(out))
        return out

    def line(self, seconds):
        out, end = b"", time.monotonic() + seconds
        while not out.endswith(b"\n"):
            if time.monotonic() > end:
                raise TimeoutError("no answer in %g s, only %r" % (seconds, out))
            out += self.port.readline()
        return out.decode().strip()

    def gone(self, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if not self.device():
                self.port.close()
                return True
            time.sleep(0.005)
        return False

    def bootsel(self, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            for f in glob.glob("/sys/bus/usb/devices/*/idVendor"):
                d = os.path.dirname(f)
                try:
                    if open(f).read().strip() == "2e8a" and open(d + "/idProduct").read().strip() == "000f":
                        return open(d + "/product").read().strip()
                except OSError:
                    pass
            time.sleep(0.05)
        return None


class Emulated:
    """firmware/emu with the boot ROM. Time is the emulated chip's."""
    fault = False                       # the emulator stops at a bus fault

    def __init__(self):
        here = os.path.dirname(os.path.abspath(__file__))
        sys.path.insert(0, os.path.join(here, "..", "emu"))
        import emu
        self.e = emu.Emu(elf=os.path.join(here, "..", "build-bare", "benchrf.elf"), boot_rom=True)

    def now(self):
        return self.e.us / 1e6

    def back(self, seconds):
        self.e.boot()
        return self.e.names["product"] == NAME

    def reopen(self):
        self.e.dtr(False)
        self.e.run(0.05)
        self.e.dtr(True)
        return True

    def send(self, line):
        self.e.send(line)

    def read(self, n, seconds):
        return self.e.bytes(n, seconds)

    def line(self, seconds):
        return self.e.line(seconds).strip()

    def gone(self, seconds):
        return self.e.until(lambda: self.e.lib.emu_usb_state() != 3, seconds, 0.002)

    def bootsel(self, seconds):
        self.e.boot()
        return self.e.names["product"]


class Test:
    def __init__(self, b):
        self.b, self.rows = b, []

    def ask(self, line, seconds=5):
        self.b.send(line)
        return self.b.line(seconds)

    def fields(self, line, seconds=5):
        text = self.ask(line, seconds)
        return {k: v for k, v in (x.split("=", 1) for x in text.split()[1:])}

    def row(self, name, good, value):
        self.rows.append({"check": name, "ok": bool(good), "value": value})
        print("%-4s %-34s %s" % ("ok" if good else "FAIL", name, value), flush=True)
        return good

    def pins(self, when):
        got = self.ask("!PINS")
        if not self.row("no pin touched, " + when, got == PINS, got):
            self.b.send(":BOOTloader")
            raise SystemExit("STOPPED: the chip has been sent to BOOTSEL")

    def run(self):
        b = self.b
        self.pins("at the start")
        t0, i0 = b.now(), self.fields("!INFO")
        self.row("chip", True, "revision number %s, boot ROM %s" % (i0["chip"], i0["rom"]))
        self.row("a clean start", i0["hangs"] == "0", "hangs %s; reset reason %s (1 also after picotool's own restart)" % (i0["hangs"], i0["reset_reason"]))
        self.row("*IDN?", ",BenchRF," in self.ask("*IDN?"), self.ask("*IDN?"))
        self.row("no error waiting", True, self.ask(":SYSTem:ERRor?"))
        self.ask("*CLS;:SYSTem:ERRor?")

        c = self.fields("!CLOCKS")
        self.row("clocks", abs(int(c["sys_khz"]) - 150000) < 300 and abs(int(c["usb_khz"]) - 48000) < 100 and abs(int(c["cycles_a_ms"]) - 150000) < 100, c)
        self.row("half a clock of the shift registers", int(c["tick_ns"].split("/")[0]) >= 100, "%s ns least/mean/most; never under 100" % c["tick_ns"])
        s = self.fields("!SPI")
        self.row("SPI, led back inside the chip", s["wrong"] == "0" and int(s["hz"]) <= 20000000, s)
        d = self.fields("!LEDS")
        z, o = ([int(x) for x in d[k].split("/")] for k in ("zero_ns", "one_ns"))
        self.row("LED pulses, inside the PIO", d["bits"] == "96" and d["wrong"] == "0" and 220 - 80 <= z[0] and z[1] <= 380 + 80 and 580 - 80 <= o[0] and o[1] <= 1000 and 1250 <= int(d["bit_ns"]) <= 1300, d)

        times = []
        for _ in range(200):
            t = b.now()
            self.ask("*IDN?")
            times.append((b.now() - t) * 1000)
        times.sort()
        self.row("200 questions, there and back", times[-1] < 500, "median %.2f ms, longest %.1f ms" % (times[100], times[-1]))
        kb, want = 256, bytes(ord("A") + k % 26 for k in range(63)) + b"\n"
        t = b.now()
        b.send("!BURST %d" % kb)
        got = b.read(kb * 1024, 30)
        t = b.now() - t
        end = b.line(5)
        self.row("%d kB to the host" % kb, got == want * (kb * 16) and end == "BURST end", "%.0f kB/s, every byte right: %s" % (kb / t, got == want * (kb * 16)))

        bad, t = [], b.now()
        for k in range(32):
            line = ":ROUTe %d,B%d" % (k % 4 + 1, k // 4 + 1)
            b.send(line)
            e = self.ask(":SYSTem:ERRor?")
            if not e.startswith("0,") or not self.ask(":ROUTe? %d" % (k % 4 + 1)).startswith("B%d" % (k // 4 + 1)):
                bad.append((line, e))
            b.send("*RST")
        self.row("32 routes on the model", not bad, bad or "%.1f s" % (b.now() - t))
        t = b.now()
        r = self.ask("*TST?", 300)
        self.row("the self-test on the model", r.startswith("0"), "%s, %.1f s" % (r, b.now() - t))
        m = self.fields("!MODEL")
        wrong = {k: v for k, v in m.items() if k in ("undefined", "direct", "held", "synth", "reference", "backfed", "unlocked", "floating", "flash", "bad_latches", "full") and v != "0"}
        self.row("the model found nothing forbidden", not wrong, wrong or m)
        self.row("the port closed and opened again", b.reopen() and ",BenchRF," in self.ask("*IDN?"), "")
        i = self.fields("!INFO")
        host, chip = b.now() - t0, (int(i["up_us"]) - int(i0["up_us"])) / 1e6
        self.row("the crystal against this computer", abs(chip / host - 1) < 500e-6, "%+.0f ppm in %.0f s (some 50 of it is USB's)" % ((chip / host - 1) * 1e6, host))
        self.row("the watchdog fed in time", int(i["poll_gap_us"]) < 1000000, "longest gap %.0f ms of %s" % (int(i["poll_gap_us"]) / 1000, i["watchdog_ms"]))
        self.row("the stack, with the model on it", int(i["stack"]) < 7500, "%s bytes" % i["stack"])
        self.pins("after all that")

        for n, how in enumerate(("!HANG", "!FAULT" if b.fault else "!HANG", "!HANG"), 1):
            t = b.now()
            b.send(how)
            left = b.gone(6)
            t = b.now() - t
            self.row("%s: the watchdog ends it" % how, left and 1.5 < t < 3, "gone after %.2f s" % t)
            if n < 3:
                self.row("and the program is back", b.back(10), "")
                i = self.fields("!INFO")
                self.row("which knows it", i["hangs"] == str(n) and i["reset_reason"] != "0", "hangs %s" % i["hangs"])
                self.pins("after hang %d" % n)
        p = b.bootsel(10)
        self.row("the third in a row leads to BOOTSEL", p == "RP2350 Boot", p)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--emulated", action="store_true")
    ap.add_argument("--out", help="write the results to this file as JSON")
    a = ap.parse_args()
    t = Test(Emulated() if a.emulated else Usb())
    why = None
    try:
        t.run()
    except (SystemExit, Exception) as x:                                # what was found up to there is worth having
        why = "%s: %s" % (type(x).__name__, x)
        print(why)
    bad = [r["check"] for r in t.rows if not r["ok"]]
    print("\n%d checks, %d failed%s" % (len(t.rows), len(bad), ": " + "; ".join(bad) if bad else "") + (", and it did not get to the end" if why else ""))
    if a.out:
        json.dump({"emulated": a.emulated, "stopped": why, "checks": t.rows}, open(a.out, "w"), indent=1)
    return 1 if bad or why else 0


if __name__ == "__main__":
    sys.exit(main())
