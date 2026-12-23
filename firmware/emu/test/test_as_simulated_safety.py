"""Every test of firmware/test/test_safety.py on the emulated board, but one."""
import pytest
from test_safety import *                                                # noqa: F401,F403

DIFFERENT = {
    "test_nothing_is_driven_into_an_rf_side_without_its_supply": "an empty jack takes 11 ms time and again to come to 1.25 V: test_findings.py",
}
for _n, _why in DIFFERENT.items():
    if _n in globals():
        globals()[_n] = pytest.mark.skip(reason=_why)(globals()[_n])
