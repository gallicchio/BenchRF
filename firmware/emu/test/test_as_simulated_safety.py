"""Every test of firmware/test/test_safety.py on the emulated board."""
import test_safety
from emuboard import CLOCK
from test_safety import *                                                # noqa: F401,F403

test_safety.time = CLOCK                                                # how long the board takes, not this PC
