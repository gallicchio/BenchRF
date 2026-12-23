"""The tests of firmware/test on the emulated board, and the emulator's own. --part 1/2 and --part 2/2 share them between two processes."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import emuboard                                                         # noqa: E402

emuboard.install()
# BENCHRF_TESTS: the tests that belong to another copy of the firmware than this repository's
sys.path.insert(0, os.environ.get("BENCHRF_TESTS", os.path.join(os.path.dirname(os.path.dirname(HERE)), "test")))


def pytest_addoption(parser):
    parser.addoption("--part", default="1/1")


def pytest_collection_modifyitems(config, items):
    k, n = map(int, config.getoption("--part").split("/"))
    items[:] = [x for i, x in enumerate(items) if i % n == k - 1]
