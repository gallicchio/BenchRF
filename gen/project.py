#!/usr/bin/env python3
"""The KiCad project file: design rules at least as strict as JLCPCB's for six layers on JLC06161H-7628, the net classes and
the custom rules.

    python3 gen/project.py      writes hardware/BenchRF.kicad_pro and .kicad_dru

JLCPCB's limits for multilayer boards (capabilities page): track and space 0.09 mm, via 0.15 mm hole in a 0.25 mm pad,
hole to hole 0.2 mm, copper to a routed edge 0.2 mm. Ours are stricter everywhere. After GPiBridge's gen/project.py.
"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import board_info as BI
import rfplan as RP
import stack

LIMITS = {
    "min_clearance": 0.127,
    "min_track_width": 0.127,
    "min_via_diameter": 0.35,                 # the controller's 0.4 mm pitch: JLCPCB's 0.2 mm drill in 0.35 mm, as on GPiBridge
    "min_through_hole_diameter": 0.2,
    "min_via_annular_width": 0.075,
    "min_microvia_diameter": 0.3,
    "min_microvia_drill": 0.1,
    "min_hole_clearance": 0.2,
    "min_hole_to_hole": 0.25,
    "min_silk_clearance": 0.0,
    "min_text_height": 0.8,
    "min_text_thickness": 0.15,
    "min_copper_edge_clearance": 0.3,
    "min_connection": 0.127,
    "solder_mask_clearance": 0.0,
    "solder_mask_min_width": 0.0,
}

RF_NETS = sorted({RP.NET_OF.get(l.net, l.net) for l in RP.LINES})
# name, track, clearance, via dia, via drill, diff-pair width, diff-pair gap
CLASSES = [
    ("Default", 0.15, 0.127, 0.45, 0.25, 0.15, 0.15),
    ("Power", 0.3, 0.127, 0.45, 0.25, 0.3, 0.2),
    ("RF50", stack.LINE_W, 0.127, stack.VIA_D, stack.VIA_DRILL, stack.LINE_W, 0.2),     # its 0.25 mm gap: the rule below
]
PATTERNS = [("Power", n) for n in ("USB_5V", "VBUS", "5V_REG", "VLED", "3V3_D", "3V3_RF", "3V3_S", "1V1")] + [("RF50", n) for n in RF_NETS]

DRU = '''(version 1)
# Written by gen/project.py.  Edit that, not this.
(rule "a pour keeps the solved gap from an RF line"
    (constraint clearance (min %gmm))
    (condition "A.Type == 'Zone' && B.NetClass == 'RF50' && B.Type == 'Track'"))
(rule "no other track or via inside an RF line's gap"
    (constraint clearance (min %gmm))
    (condition "A.NetClass == 'RF50' && A.Type == 'Track' && (B.Type == 'Track' || B.Type == 'Via') && A.NetName != B.NetName"))
(rule "the end-launch jacks' pads reach the board's edge"
    (severity ignore)
    (constraint edge_clearance (min 0mm))
    (condition "A.Type == 'Pad' && A.memberOfFootprint('J*')"))
''' % (stack.LINE_GAP - 0.001, 0.2)


def write(hw):
    path = os.path.join(hw, BI.NAME + ".kicad_pro")
    pro = {}
    if os.path.exists(path):
        try:
            pro = json.load(open(path))
        except Exception:
            pro = {}
    pro["meta"] = {"filename": BI.NAME + ".kicad_pro", "version": 3}
    board = pro.setdefault("board", {})
    ds = board.setdefault("design_settings", {})
    ds.setdefault("defaults", {})
    ds["rules"] = LIMITS
    sev = ds.setdefault("rule_severities", {})
    for k in ("silk_over_copper", "silk_overlap", "silk_edge_clearance", "text_height", "text_thickness",
              "copper_edge_clearance", "holes_co_located", "solder_mask_bridge",
              "duplicate_footprints", "missing_footprint", "extra_footprint", "unresolved_variable",
              "net_conflict", "invalid_outline", "malformed_outline", "through_hole_pad_without_hole",
              ):
        sev[k] = "error"
    # KiCad's courtyards keep 0.25 mm round a part, twice what an RF chain can afford: gen/board.py checks its own 0.15 mm
    # between pads and bodies. A footprint "mismatch" here is the solid joint gen/copper.py gives the RF parts' ground pads.
    for k in ("courtyards_overlap", "lib_footprint_mismatch", "lib_footprint_issues", "footprint_symbol_mismatch", "footprint_type_mismatch", "padstack"):
        sev[k] = "ignore"
    sev["isolated_copper"] = "warning"
    # findings reviewed and right as they are, with their reasons
    ex = os.path.join(BI.CHECKS, "drc_exclusions.json")
    ds["drc_exclusions"] = json.load(open(ex)) if os.path.exists(ex) else []
    net = pro.setdefault("net_settings", {})
    net["classes"] = [{"name": n, "track_width": tw, "clearance": cl, "via_diameter": vd, "via_drill": vdr,
                       "diff_pair_width": dw, "diff_pair_gap": dg, "diff_pair_via_gap": dg, "bus_width": 12,
                       "wire_width": 6, "line_style": 0, "microvia_diameter": 0.3, "microvia_drill": 0.1,
                       "pcb_color": "rgba(0, 0, 0, 0.000)", "schematic_color": "rgba(0, 0, 0, 0.000)",
                       "priority": 2147483647 if n == "Default" else 0, "tuning_profile": ""}
                      for n, tw, cl, vd, vdr, dw, dg in CLASSES]
    net["netclass_patterns"] = [{"netclass": c, "pattern": p} for c, p in PATTERNS]
    net.setdefault("meta", {"version": 4})
    sch = pro.setdefault("schematic", {})
    sch.setdefault("meta", {"version": 1})
    erc = sch.setdefault("erc", {})
    erc.setdefault("rule_severities", {})
    pro.setdefault("libraries", {"pinned_footprint_libs": [], "pinned_symbol_libs": []})
    pro.setdefault("pcbnew", {"last_paths": {}, "page_layout_descr_file": ""})
    pro.setdefault("sheets", [])
    pro["text_variables"] = {"REV": BI.REV, "DATE": BI.DATE}
    with open(path, "w") as f:
        json.dump(pro, f, indent=2)
    with open(os.path.join(hw, BI.NAME + ".kicad_dru"), "w") as f:
        f.write(DRU)
    return path


if __name__ == "__main__":
    print(write(BI.HW))
