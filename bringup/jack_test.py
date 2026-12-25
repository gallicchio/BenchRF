#!/usr/bin/env python3
"""Is the centre pin of every jack soldered? A guided check for the jacks that were soldered by hand, with a short or a 50 ohm load in your hand.

    python3 bringup/jack_test.py                    the unit on this computer's USB
    python3 bringup/jack_test.py --port /dev/ttyACM0 --seconds 5

Nothing else finds this fault. A jack whose pin does not touch its pad looks like an empty jack: its 1.25 V comes from the board's side of the joint, and
the self-test, *TST?, passes with every pin off (simulated: firmware/test/test_jacks.py).

Unplug everything, start it, and screw the short on one jack after another, in any order. It says which jack it sees fall to 0 V, watches it for some
seconds while you push the plug from side to side, and says whether the joint held. A jack about which it says nothing has no joint.
It only reads: nothing is switched and nothing is connected. B1 to B8 and I1 to I4 have a DC tap and are done here; at the others an ohmmeter is needed,
and it lists where to put it. What it does not see: a blocking capacitor that has come off, behind the pin. A network analyzer does (PLAN.md, test 5).
Standard library only. Tried on the firmware's simulator; not yet on a real board.
"""
import argparse
import glob
import os
import select
import sys
import termios
import time
import tty

BY_ID = "/dev/serial/by-id/usb-Gallicchio_BenchRF*-if00"
TAPPED = {**{"B%d" % k: "J%d" % k for k in range(1, 9)}, **{"I%d" % k: "J1%d" % k for k in range(1, 5)}}
OHMMETER = [*(("E%d%s" % (k, s), "J2%d" % (2 * k - 1 + (s == "B")), "to pad 1 of C122%d" % (2 * k - 1 + (s == "B"))) for k in range(1, 5) for s in "AB"),
            ("AUX1", "J31", "to pad 1 of C1231"), ("AUX2", "J32", "to pad 1 of C1232"), ("TRIG IN", "J41", "to pad 1 of R902"),
            ("TRIG OUT", "J42", "to pad 2 of R904")]
JOINED = 0.30       # V: a short or a load is on the tap. The unit's DC is up to 0.10 V off before :MEASure:VOLTage:ZERO (docs/COMMANDS.md)
BREAK = 0.10        # V over the jack's own reading with the plug on: the pin has let go for a few milliseconds (it climbs to 1.25 V with 11 ms)


class Unit:
    def __init__(self, port):
        self.fd = os.open(port, os.O_RDWR | os.O_NOCTTY)
        tty.setraw(self.fd, termios.TCSANOW)
        termios.tcflush(self.fd, termios.TCIOFLUSH)
        self.buf = b""
        os.write(self.fd, b"\n")
        if ",BenchRF," not in self.ask("*IDN?"):
            raise SystemExit("%s is not a BenchRF" % port)

    def ask(self, line, wait=3.0):
        os.write(self.fd, line.encode() + b"\n")
        end = time.monotonic() + wait
        while b"\n" not in self.buf:
            if not select.select([self.fd], [], [], max(0, end - time.monotonic()))[0]:
                raise SystemExit("no answer to %s" % line)
            self.buf += os.read(self.fd, 4096)
        got, self.buf = self.buf.split(b"\n", 1)
        return got.decode("ascii", "replace").strip()

    def volts(self, jack):
        v, what = self.ask(":MEASure:VOLTage? " + jack).split(",")
        return float(v), what


def say(*words):
    print(*words, flush=True)


def by_ohmmeter():
    return ["%-8s %s  %s" % x for x in OHMMETER]


def watch(u, jack, seconds):
    """(readings, breaks) of a jack with its plug on, while somebody moves it."""
    time.sleep(0.05)                                                    # the plug has bounced, and the tap has settled
    level = min(JOINED - BREAK, sorted(u.volts(jack)[0] for _ in range(15))[7])     # a pin that let go meanwhile is no level to compare with
    n = breaks = 0
    was, end = False, time.monotonic() + seconds
    while time.monotonic() < end:
        off = u.volts(jack)[0] > level + BREAK
        n, breaks, was = n + 1, breaks + (off and not was), off
    return n, breaks


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--port", help="the unit's serial port, when there is more than one")
    ap.add_argument("--seconds", type=float, default=5, help="how long each plug is watched while you move it")
    a = ap.parse_args()
    ports = [a.port] if a.port else glob.glob(BY_ID)
    if len(ports) != 1:
        raise SystemExit("no BenchRF found on USB" if not ports else "several units: say which with --port\n  " + "\n  ".join(ports))
    u = Unit(ports[0])
    if set(u.ask(":ROUTe?").split(",")) != {"NONE"} or u.ask(":LINK?") != "NONE":
        raise SystemExit("something is connected on this unit: end that first (:ROUTe:CLEar). This check switches nothing by itself")
    busy = [j for j in TAPPED if u.volts(j)[1] != "OPEN"]
    if busy:
        say("Not empty: %s. Unplug it; with nothing plugged in, the pin or its pad is shorted to ground or to another voltage. Look there first." % ", ".join(
            "%s (%s) reads %.2f V" % (j, TAPPED[j], u.volts(j)[0]) for j in busy))
        return 2
    say("Every jack reads as empty. Screw a short or a 50 ohm load on one jack after another. If nothing is said within two seconds, that pin has no joint.")
    say("Ctrl-C ends it.")
    held, broke, on = [], [], None
    try:
        while len(held) < len(TAPPED):
            for j in TAPPED:
                v, what = u.volts(j)
                if j == on:
                    on = None if what == "OPEN" else on                 # the plug is off again: this jack may be tried once more
                elif j not in held and what == "DC" and abs(v) < JOINED:
                    on = j
                    say("%-3s (%s): joined. Push the plug from side to side for %g s ..." % (j, TAPPED[j], a.seconds))
                    n, breaks = watch(u, j, a.seconds)
                    broke = [x for x in broke if x != j] + ([j] if breaks else [])
                    held += [] if breaks else [j]
                    left = [x for x in TAPPED if x not in held]
                    say("     %s" % ("LET GO %d times in %d readings: solder it again" % (breaks, n) if breaks else "held, %d readings" % n)
                        + (". Left: " + " ".join(left) if left else ""))
            time.sleep(0.02)
    except KeyboardInterrupt:
        say("")
    never = [j for j in TAPPED if j not in held and j not in broke]
    say("Held: %s" % (" ".join(held) or "none"))
    if broke:
        say("LET GO: %s" % " ".join("%s (%s)" % (j, TAPPED[j]) for j in broke))
    if never:
        say("NOT SEEN, not tried or no joint: %s" % " ".join("%s (%s)" % (j, TAPPED[j]) for j in never))
    say("These have no DC tap. With an ohmmeter and USB unplugged, from the centre contact inside the jack, under 1 ohm:")
    for x in by_ohmmeter():
        say("  " + x)
    return 1 if broke or never else 0


if __name__ == "__main__":
    sys.exit(main())
