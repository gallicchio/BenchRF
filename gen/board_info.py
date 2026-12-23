"""The board's identity and paths, in one place: the title blocks, the silkscreen, the checks and the release read it."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAME = "BenchRF"
TITLE = "BenchRF"
TAGLINE = "An RF switch matrix for the bench: 4 instruments to 8 board ports, 10 MHz to 6 GHz, with standards on every port"
REV = "A"
DATE = "2026-12-23"
AUTHORS = "Jason Gallicchio and Claude"
DESIGNER = "Jason Gallicchio"
URL = "github.com/gallicchio/BenchRF"
LICENCE = "Hardware CERN-OHL-P-2.0, software MIT"
HW = os.path.join(ROOT, "hardware")
PCB = os.path.join(HW, NAME + ".kicad_pcb")
SCH = os.path.join(HW, NAME + ".kicad_sch")
CHECKS = os.path.join(HW, "checks")
NETLIST = os.path.join(CHECKS, "netlist.net")     # KiCad's netlist of the drawn schematic (gen/draw.py)
RELEASE = os.path.join(ROOT, "mfg", "release")
import stack as _ST                                                     # noqa: E402
PCB_LAYERS = _ST.N
STACKUP = _ST.NAME
