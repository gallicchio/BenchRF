"""What every control line does with no firmware, from the schematic's netlist: each PE42482's V1-V4 through its pull, OE, the
attenuators' LE, the synthesizer's lines, addresses. Run in project/."""
import sys; sys.path.insert(0, '../work')
import nets as N
nets, pin = N.nets, {}
for n, ps in nets.items():
    for p in ps: pin[(p[0], p[1])] = n
def other(ref, p):
    if ref.startswith('RN'): return pin.get((ref, str(9 - int(p))))
    return pin.get((ref, '2' if p == '1' else '1'))
def pulls(net): return [(p[0], other(p[0], p[1])) for p in nets[net] if p[0][0] == 'R']
sw = sorted({r for (r, p) in pin if r[0] == 'U' and (r, '25') in pin and pin.get((r, '1')) == 'GND' and pin.get((r, '24')) != 'GND'}, key=lambda r: int(r[1:]))
bad = 0
for r in sw:
    s = [[q[1] for q in pulls(pin[(r, p)])] for p in ('9', '10', '11', '12')]
    ok = s == [['GND'], ['GND'], ['GND'], ['3V3_RF']] and pin[(r, '8')] == '3V3_RF'; bad += not ok
    if not ok: print(r, s, pin[(r, '8')])
print(len(sw), 'switches; not terminated without firmware:', bad)
for n in ('SR_OE_N', 'ATT1_LE', 'ATT2_LE', 'SYN_PWR_EN', 'FL_CS_N', 'TRIG_OUT', 'SR_CLK', 'SR_LATCH', 'RF_CLK', 'RF_DAT', 'SCL', 'SDA', 'BOOT', 'LED_IN'):
    if n in nets: print('%-11s' % n, pulls(n))
for r, ps in (('U92', '9 11 12 13'), ('U91', '9 11 12 13'), ('U93', '4')): print(r, [(p, pin.get((r, p))) for p in ps.split()])
