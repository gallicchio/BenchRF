#!/usr/bin/env python3
"""Reproduce source-safety findings on the unmodified simulated board."""
import json
import os
import sys

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(D, "project")
sys.path.insert(0, os.path.join(P, "firmware", "test"))
from simboard import Board

results = {}


def skipped_stimulus(name, plant, jack):
    with Board() as b:
        b.side(plant)
        reply = b.ask("*TST?")
        state = b.state()
        results[name] = {
            "plant": plant,
            "reply": reply,
            "source_rf_stimulus": state["source_rf_stimulus"],
            "source_dc_stimulus": state["source_dc_stimulus"],
            "untested": b.ask(":SELFtest:UNTESTED?"),
            "breaches": b.breaches(),
        }


def delayed_enable(name, plant):
    with Board() as b:
        b.do(":SOURce:PORT 6")
        b.side(plant)
        b.side("advance 0.1")
        b.send(":SOURce:STATe ON")
        results[name] = {
            "plant": plant,
            "error_count": b.ask(":SYSTem:ERRor:COUNt?"),
            "source_state": b.ask(":SOURce:STATe?"),
            "trace_B6": b.side("trace B6")["trace"],
            "synth": b.state()["synth"],
            "breaches": b.breaches(),
        }


skipped_stimulus("selftest_rf_live_B5", "rf B5 12 2400", "B5")
skipped_stimulus("selftest_dc_B4", "dc B4 0", "B4")
delayed_enable("delayed_enable_rf_B6", "rf B6 10 2400")
delayed_enable("delayed_enable_dc_B6", "dc B6 3.3")
print(json.dumps(results, indent=2, sort_keys=True))

assert results["selftest_rf_live_B5"]["source_rf_stimulus"] > 0, "did not count RF-live self-test stimulus"
assert results["selftest_dc_B4"]["source_dc_stimulus"] > 0, "did not count DC-live self-test stimulus"
assert results["delayed_enable_rf_B6"]["source_state"] == "ON"
assert results["delayed_enable_rf_B6"]["error_count"] == "0"
assert results["delayed_enable_dc_B6"]["source_state"] == "ON"
assert results["delayed_enable_dc_B6"]["error_count"] == "0"
