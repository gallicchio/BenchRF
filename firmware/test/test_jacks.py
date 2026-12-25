"""A jack's centre pin that is not soldered, and a blocking capacitor that has come off: what the self-test sees of them, which is nothing, and
bringup/jack_test.py, which finds the pin. The jacks are soldered by hand."""
import os
import re
import signal
import subprocess
import sys
import threading
import time

import pytest

sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", d) for d in ("bringup", "gen")]
import circuit as CI                                                    # noqa: E402
import jack_test                                                        # noqa: E402
from simboard import Board                                              # noqa: E402

JACKS = list(CI.JACK)


@pytest.fixture
def b():
    with Board() as x:
        yield x


@pytest.mark.parametrize("fault", ["pin_off %s 1", "cap_off %s 0.03"])    # 0.03 ns: the 5 mm from the edge to the capacitor
def test_the_selftest_does_not_see_the_jacks_joints(b, fault):
    """Not what one would wish, but what docs/COMMANDS.md says. If this ever fails, the self-test has become better: say so there."""
    for j in JACKS:
        b.side(fault % j)
    assert b.ask("*TST?") == "0" and b.ask(":SELFtest:SUMMary?") == "PASS,180,0,0,0,28"


def test_a_plug_on_a_jack_without_a_joint_is_not_seen(b):
    for fault, reads in (("pin_off B3 1", "OPEN"), ("pin_off B3 0", "DC")):
        b.side(fault)
        b.side("dc B3 0")
        b.side("advance 0.1")
        assert b.ask(":MEASure:VOLTage? B3").endswith(reads)


def run(b, *plugs, seconds=0.3):
    """jack_test.py with somebody at the jacks: each plug is (jack, whether it is seen, [(seconds after that, what happens)]), and is taken off again.
    Ctrl-C at the end. The seconds are this computer's: the simulator's own clock runs ahead with every reading, so its `later` will not do here."""
    p = subprocess.Popen([sys.executable, "-u", jack_test.__file__, "--port", b.port, "--seconds", str(seconds)], stdout=subprocess.PIPE, text=True)
    late = threading.Timer(60, p.kill)
    late.start()
    out = []

    def until(word, most=1000):
        for _ in range(most):
            line = p.stdout.readline()
            assert line, "".join(out)
            out.append(line)
            if word in line:
                return
    try:
        until("Ctrl-C ends it")
        for jack, seen, during in plugs:
            b.side("dc %s 0" % jack)
            if seen:
                until("joined")
                for s, f in during:
                    time.sleep(s)
                    b.side(f)
                until("readings")
            b.side("dc %s open" % jack)
        if p.poll() is None and len(plugs) < 12:
            p.send_signal(signal.SIGINT)
        out.append(p.stdout.read())
        return p.wait(), "".join(out)
    finally:
        late.cancel()
        p.kill()
        p.wait()


def test_jack_test_passes_a_good_board(b):
    code, said = run(b, *[(j, True, []) for j in jack_test.TAPPED])
    assert code == 0 and "Held: " + " ".join(jack_test.TAPPED) in said and "NOT SEEN" not in said and "LET GO" not in said, said


def test_jack_test_misses_no_open_pin_and_no_loose_one(b):
    """B2 has no joint. I3 lets go for a while when it is pushed. I4 lets go at once, before the check has its level, and stays off."""
    b.side("pin_off B2 1")
    code, said = run(b, ("B1", True, []), ("B2", False, []), ("I3", True, [(0.4, "pin_off I3 1"), (0.2, "pin_off I3 0")]),
                     ("I4", True, [(0, "pin_off I4 1")]), seconds=1)
    assert code == 1 and "Held: B1\n" in said and "LET GO: I3 (J13) I4 (J14)" in said and "B2 (J2)" in said.split("NOT SEEN")[1].split("\n")[0], said


def test_jack_test_does_not_start_on_a_board_in_use_or_shorted(b):
    go = lambda: subprocess.run([sys.executable, jack_test.__file__, "--port", b.port], capture_output=True, text=True, timeout=20)   # noqa: E731
    b.side("dc B7 0")
    b.side("advance 0.1")
    r = go()
    assert r.returncode == 2 and "B7 (J7)" in r.stdout
    b.side("dc B7 open")
    b.side("advance 0.2")
    b.do(":ROUTe 1,B3")
    r = go()
    assert r.returncode == 1 and "something is connected" in r.stderr and b.ask(":ROUTe? 1") == "B3"


def test_jack_test_names_the_parts_of_the_circuit():
    """The pads that it sends a person to are on the jack's pin."""
    c = CI.build()
    at = lambda ref, pin: c.parts[ref].net[pin]                         # noqa: E731
    assert {**jack_test.TAPPED, **{n: r for n, r, _ in jack_test.OHMMETER if "TRIG" not in n}} == dict(CI.JACK)
    for name, ref, how in jack_test.OHMMETER:
        m = re.search(r"pad (\d) of (\w+)", how)
        assert at(m[2], m[1]) == at(ref, "1"), name
