"""Every test of firmware/test/test_safety.py on the emulated board, but three."""
import pytest
import test_safety
from emuboard import CLOCK
from test_safety import *                                                # noqa: F401,F403

test_safety.time = CLOCK                                                # how long the board takes, not this PC

SLOW_JACK = "an empty jack comes to its 1.25 V with 11 ms (1.1 M and 10 nF), which the simulator does not have: test_findings.py"
DIFFERENT = {
    "test_nothing_is_driven_into_an_rf_side_without_its_supply": SLOW_JACK,
    "test_no_line_rests_high": SLOW_JACK,
    "test_a_cable_may_be_plugged_in_and_out": SLOW_JACK,
}
for _n, _why in DIFFERENT.items():
    if _n in globals():
        globals()[_n] = pytest.mark.skip(reason=_why)(globals()[_n])
