"""Every test of firmware/test/test_docs.py on the emulated board."""
import test_docs
from test_docs import *                                                # noqa: F401,F403

THEIRS = test_docs.examples


# the simulator's noise makes these numbers; here the amplifiers' offset and the converters' leakage do, and they are others
OURS = {":MEASure:VOLTage:ZERO?": "...0.0...", ":SYSTem:VOLTage?": "5.0..."}


def examples():
    return [(s, c, k, OURS.get(c, w), n) for s, c, k, w, n in THEIRS()]


test_docs.examples = examples
