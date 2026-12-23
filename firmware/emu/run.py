#!/usr/bin/env python3
"""run.py: the emulator's regression, in two processes at nice 19. --all: with the long self-tests of firmware/test. Anything else goes to pytest."""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import emu                                                              # noqa: E402

LONG = "not_as_computed or does_not_move or wrong_standard or measures_the_board or stuck_register_bit or its_own_readings"

if __name__ == "__main__":
    args = sys.argv[1:]
    everything = "--all" in args
    args = [a for a in args if a != "--all"]
    if not os.path.exists(emu.ELF):
        sys.exit("no %s: python3 firmware/build.py makes it" % emu.ELF)
    emu.build()                                                         # once, before two of them want it
    if not everything and "-k" not in args:
        args += ["-k", "not (%s)" % LONG]
    run = [subprocess.Popen(["nice", "-n", "19", sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--part", "%d/2" % k, os.path.join(HERE, "test"), *args])
           for k in (1, 2)]
    sys.exit(max(p.wait() for p in run))
