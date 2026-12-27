"""The board's identity and paths, in one place: the title blocks, the silkscreen, the checks and the release read it."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAME = "BenchRF"
TITLE = "BenchRF"
TAGLINE = "An RF switch matrix for the bench: 4 instruments to 8 board ports, 10 MHz to 6 GHz, with standards on every port"
REV = "A"
DATE = "2026-12-26"                                     # of the layout: the day its copper last changed
AUTHORS = "Jason Gallicchio and Claude"
DESIGNER = "Jason Gallicchio"
URL = "github.com/gallicchio/BenchRF"
LICENCE = "Hardware CERN-OHL-P-2.0, software MIT"
# what a jack stands, said once: the silkscreen, the case's lid and the schematic print these. docs/COMMANDS.md, "How much it stands", has the reasons
LIMITS = ("RF jacks: +20 dBm at most, +18 under 100 MHz", "power this board first, switch it off last",
          "DC 25 V: connect it, then switch it on", "TRIG IN: 0 to 5 V. TRIG OUT: 3.3 V output")
RF_LIMIT, DC_LIMIT = "+20 dBm (+18 dBm under 100 MHz)", "25 V DC"
LID_LIMITS = ("RF jacks: +20 dBm (+18 under 100 MHz), 25 V DC at most", "BenchRF on first; connect DC, then switch it on")
HW = os.path.join(ROOT, "hardware")
PCB = os.path.join(HW, NAME + ".kicad_pcb")
SCH = os.path.join(HW, NAME + ".kicad_sch")
CHECKS = os.path.join(HW, "checks")
NETLIST = os.path.join(CHECKS, "netlist.net")     # KiCad's netlist of the drawn schematic (gen/draw.py)
RELEASE = os.path.join(ROOT, "mfg", "release_jacks_by_hand")
import stack as _ST                                                     # noqa: E402
PCB_LAYERS = _ST.N
STACKUP = _ST.NAME
