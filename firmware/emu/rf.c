/* rf.c: where a signal goes, and what the detectors read. The network's loss and delay are firmware/test/sim_rf.c's, the same as in the
 * host's simulator; the wiring is not: emu.py walks KiCad's netlist from every switch pin, through its capacitor, to what is at the other
 * end, and fills sim_wires. The switches are where their control pins put them. */
#include <math.h>
#include <string.h>
#include "board.h"
#include "rf.h"
#define sim_wires sim_wires_of_the_generator
#include "sim_tables.h"
#undef sim_wires
static sim_wire sim_wires[26][9];
#include "sim_rf.c"

sim_state S;
breaches breach;
static int det_hears[2] = {0, 1};   /* each detector: 0 the meter's pad, 1 the reflectometer's, -1 neither */
static double det_v[2];
static bool dirty = true;
static u64 over_from;

uint64_t sim_ns(void) { return now / 12; }
sim_synth sim_synth_now(void) { return (sim_synth){synth_rail(), synth_hz(), synth_hz() > 0 ? synth_dbm() : -99}; }

static void update(void)
{
    bool moved = false;
    dirty = false;
    for (int s = 0; s < 26; s++) { moved |= S.at[s] != sw_at(s); S.at[s] = sw_at(s); S.code[s] = sw_code(s); }
    for (int j = 0; j < N_JK && moved; j++) { int to = sim_meets(j); S.met[j] |= to < 0 ? 0 : 1u << to; }
    S.att[0] = att_db(0); S.att[1] = att_db(1);
    double m = sim_meter_dbm(), hz = synth_hz();
    for (int k = 0; k < 2; k++)
        det_v[k] = det_hears[k] < 0 ? sim_detector_volts(-70, 1e9) : sim_detector_volts(det_hears[k] ? sim_reflectometer_dbm() : m, hz > 0 ? hz : S.rf_hz);
    if (m > S.over_dbm) { if (!over_from) over_from = now; }
    else if (over_from) { double us = (double)(now - over_from) / 12000; if (us > S.over_us_max) S.over_us_max = us; over_from = 0; }
}
void rf_changed(void)               /* the switches of one latch settle one after another at the same moment: looked at once, a little later */
{
    static event ev;
    extern void rf_due(void *);
    dirty = true;
    event_at(&ev, now + NS(1), rf_due, NULL);
}
void rf_due(void *x) { (void)x; update(); }
void rf_tick(void) { if (dirty) update(); }
double rf_detector(part *p, bool second) { (void)p; if (dirty) update(); return det_v[second]; }

/* ---- for emu.py */
double S_over_dbm = 100;
void emu_rf_init(void)
{
    memset(&S, 0, sizeof S);
    S.chain_bit = S.out_bit = -1;
    S.rf_hz = 1e9;
    S.over_dbm = 100;
    for (int s = 0; s < N_SW; s++) { S.stuck[s] = -1; for (int k = 0; k < 9; k++) S.std[s][k] = -1; }
    for (int j = 0; j < N_JK; j++) { S.tap_off[j] = NAN; S.dc[j] = NAN; S.rf_dbm[j] = -INFINITY; }
    sim_rf_model(1.02, 1.08, 0.045);
    sim_rf_mismatch(0.07, 0.18, 1);
    memcpy(sim_wires, sim_wires_of_the_generator, sizeof sim_wires);
    sim_rf_lengths(0, 0);
}
void emu_wire(int s, int p, int kind, int sw, int pin, double ohms, double mm, int vias) { sim_wires[s][p] = (sim_wire){(u8)kind, (u8)sw, (u8)pin, (float)ohms, (float)mm, (u8)vias}; }
void emu_wire_theirs(int s, int p, double *v) { const sim_wire *w = &sim_wires_of_the_generator[s][p]; v[0] = w->kind; v[1] = w->sw; v[2] = w->pin; v[3] = w->ohms; v[4] = w->mm; v[5] = w->vias; }
void emu_wires_done(void) { sim_rf_lengths(0, 0); dirty = true; }
void emu_detector(int k, int hears) { det_hears[k] = hears; }
const char *emu_switch_name(int k) { return sim_switch_name[k]; }
const char *emu_jack_name(int k) { return sim_jack_name[k]; }
void emu_trace(int jack, char *out, int size) { update(); sim_trace(jack, out, (size_t)size); }
void emu_rf(int jack, double dbm, double hz) { S.rf_dbm[jack] = dbm; if (hz > 0) S.rf_hz = hz; rf_changed(); }
void emu_dc(int jack, double v) { S.dc[jack] = v; rf_changed(); }
void emu_standard(int s, int k, double ohm) { S.std[s][k] = ohm; rf_changed(); }
void emu_model(int what, double a, double b, double c) { if (what == 0) sim_rf_model(a, b, c); else if (what == 1) sim_rf_lengths(a, (unsigned)b); else if (what == 2) sim_rf_mismatch(a, b, (unsigned)c); else if (what == 3) S.source_level = a; else if (what == 4) { S_over_dbm = S.over_dbm = a; S.over_us_max = 0; over_from = 0; } rf_changed(); }
void emu_levels(double *v) { update(); v[0] = sim_meter_dbm(); v[1] = sim_reflectometer_dbm(); v[2] = synth_rail(); v[3] = synth_hz(); v[4] = synth_hz() > 0 ? synth_dbm() : -99; v[5] = S.att[0]; v[6] = S.att[1]; v[7] = over_from ? fmax(S.over_us_max, (double)(now - over_from) / 12000) : S.over_us_max; }
void emu_met(u32 *v, int clear) { memcpy(v, S.met, sizeof S.met); if (clear) memset(S.met, 0, sizeof S.met); }
void emu_pair(int a, int b, int c, int d, double db) { S.pair[0] = a; S.pair[1] = b; S.pair[2] = c; S.pair[3] = d; S.pair_db = db; rf_changed(); }
void emu_breaches(int *v, int clear) { memcpy(v, &breach, sizeof breach); if (clear) memset(&breach, 0, sizeof breach); }
