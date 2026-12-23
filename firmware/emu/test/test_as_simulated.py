"""Every test of firmware/test/test_board.py on the emulated board. Those left out ask for what only the host's simulator has: README.md says why,
and test_life.py has their like."""
import pytest
from test_board import *                                                # noqa: F401,F403
from test_board import b                                                # noqa: F401

DIFFERENT = {
    "test_the_tables_are_what_gen_says_now": "about gen/, not about the board",
    "test_the_parser": "the serial number is the chip's own here",
    "test_list_by_timer": "looks at the moment of the change: queries take time on the real one",
    "test_list_by_trigger_and_command": "three edges at the same moment: impossible at a pin",
    "test_dc_is_refused": "at a limit of 0 V one step of the converter is a change: which reading flickers is not the simulator's",
}
for _n, _why in DIFFERENT.items():
    globals()[_n] = pytest.mark.skip(reason=_why)(globals()[_n])
