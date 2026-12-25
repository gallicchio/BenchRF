/* sim_rf.c: a signal's way through the switches: from net to net as the circuit's netlist has it (sim_tables.h), each switch
 * wherever its control pins or a planted fault have put it. Loss, delay and one reflection at the far end; no more than that. */
#include <complex.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
#include "sim.h"
#include "sim_tables.h"

#define FLOOR_DBM -62.0
#define LEAK_DB 48.0                /* what goes round every open switch together: a rough figure for PE42482s in a row */

#define JACK_NS 0.046               /* an SMA jack with nothing on it: 9.52 mm of PTFE */

/* kind: sim_tables.h's W_, or -1: a switch's own 50 ohm. gamma: the end's reflection. back: all that comes back to where the walk
 * began, the end's and each closed switch's own */
typedef struct { double db, ns; int kind, sw, pin; double gamma; double complex back; } walk_end;

static const char *const rf_name[9] = {"OFF", "RF1", "RF2", "RF3", "RF4", "RF5", "RF6", "RF7", "RF8"};
static const char *const kind_name[] = {"OPEN", "SHORT", "", "", "", "METER", "SOURCE", ""};

static double between(const float v[2], double hz) { return v[0] + (v[1] - v[0]) * (hz / 1e9 - 1) / 5; }

/* How this board differs from what was computed for it. At the start: a little off, as a real one will be */
void sim_rf_model(double delay, double loss, double switch_ns)
{
    S.delay_is = delay;
    S.loss_is = loss;
    S.switch_ns = switch_ns;
}

/* What a switch itself reflects where a signal enters it: closed, and off. The phase is anything, another at each pin */
void sim_rf_mismatch(double closed, double off, unsigned seed)
{
    S.match_closed = closed;
    S.match_off = off;
    S.match_seed = seed;
}

static double complex own(double size, int sw, int pin, int at)
{
    uint64_t h = S.match_seed * 0x9e3779b97f4a7c15u + (uint64_t)(sw * 81 + pin * 9 + at) * 0xbf58476d1ce4e5b9u;
    h = (h ^ h >> 30) * 0xbf58476d1ce4e5b9u;        /* splitmix64: two neighbours must have nothing to do with each other */
    h = (h ^ h >> 27) * 0x94d049bb133111ebu;
    return size * cexp(2 * M_PI * I * (double)(h >> 40 & 0xffff) / 65536.0);
}

static double complex both_ways(double db, double ns, double hz) { return pow(10, -2 * db / 20) * cexp(-4 * M_PI * I * hz * 1e-9 * ns); }

/* Every line longer or shorter by up to this much, each by its own random amount; one line's two ends agree. */
void sim_rf_lengths(double mm, unsigned seed)
{
    for (int s = 0; s < N_SW; s++)
        for (int p = 0; p <= 8; p++) {
            const sim_wire *w = &sim_wires[s][p];
            seed = seed * 1103515245u + 12345u;
            double r = ((seed >> 8 & 0xffff) / 65535.0 * 2 - 1) * mm;
            bool seen = w->kind == W_SWITCH && (w->sw < s || (w->sw == s && w->pin < p));
            S.mm[s][p] = seen ? S.mm[w->sw][w->pin] : w->mm > 0 ? fmax(0, w->mm + r) : 0;
        }
}

static void add(char *text, size_t size, const char *a, const char *b)
{
    size_t n = strlen(text);
    snprintf(text + n, size - n, "%s%s%s", a, *b ? "." : "", b);
}

static bool pin_of(int kind, int index, int not_sw, int *sw, int *pin)
{
    for (*sw = 0; *sw < N_SW; ++*sw)
        for (*pin = 0; *pin <= 8; ++*pin) {
            const sim_wire *w = &sim_wires[*sw][*pin];
            if (*sw != not_sw && w->kind == kind && (kind != W_JACK || w->sw == index))
                return true;
        }
    return false;
}

/* From a switch's pin inward: along each switch's closed throw, along each line, until something ends it. */
static walk_end walk(int sw, int pin, double hz, char *text, size_t size)
{
    walk_end w = {0, 0, -1, sw, pin, S.match_off, 0};
    double more = S.pair_db > 0 && S.at[S.pair[0]] == S.pair[1] && S.at[S.pair[2]] == S.pair[3] ? S.pair_db : 0;
    for (int hops = 0; hops < 40; hops++) {
        int at = S.at[sw];
        bool off = pin ? at != pin : !at;
        if (text) {
            if (*text)
                add(text, size, " ", "");
            add(text, size, sim_switch_name[sw], off ? "OFF" : rf_name[at]);
        }
        w = (walk_end){w.db, w.ns, -1, sw, pin, S.match_off, w.back};
        w.back += both_ways(w.db, w.ns, hz) * own(off ? S.match_off : S.match_closed, sw, pin, off ? 0 : at);
        if (off)
            return w;
        int out = pin ? 0 : at;
        const sim_wire *l = &sim_wires[sw][out];
        w.db += (between(sim_sw_loss[at], hz) + S.mm[sw][out] * between(sim_mm_loss, hz) + l->vias * between(sim_via_loss, hz)) * S.loss_is;
        w.ns += S.switch_ns + S.mm[sw][out] / SIM_MM_PER_NS * S.delay_is + (l->kind != W_JACK ? 0 : S.cut_ns[l->sw] > 0 ? -S.cut_ns[l->sw] : S.pin_off[l->sw] ? 0 : JACK_NS);
        w.kind = l->kind;
        w.pin = out;
        if (l->kind == W_SWITCH) {
            sw = l->sw;
            pin = l->pin;
        } else if (l->kind == W_ATT) {              /* both attenuators, and on into the other mode switch */
            int s = sw;
            w.db += S.att[0] + S.att[1] + 2 * 1.5;  /* PE43711: 1.3 to 1.7 dB each at no attenuation */
            if (text)
                snprintf(text + strlen(text), size - strlen(text), " ATT%.2f", S.att[0] + S.att[1]);
            pin_of(W_ATT, 0, s, &sw, &pin);
        } else {
            double ohm = S.std[sw][out] >= 0 ? S.std[sw][out] : l->kind == W_GND ? 0 : l->kind == W_OHMS ? l->ohms : 1e9;
            w.gamma = l->kind == W_METER || l->kind == W_SOURCE ? 0.05 : l->kind == W_JACK && !isnan(S.dc[l->sw]) && !S.pin_off[l->sw] && !(S.cut_ns[l->sw] > 0) ? 0.1
                      : (ohm - 50) / (ohm + 50);
            w.db += more;
            w.back += both_ways(w.db, w.ns, hz) * w.gamma;
            return w;
        }
    }
    return w;
}

/* The same way with nothing calculated: it is walked for every jack at every latch */
int sim_meets(int jack)
{
    int sw, pin;
    pin_of(W_JACK, jack, -1, &sw, &pin);
    for (int hops = 0; hops < 40; hops++) {
        if (pin ? S.at[sw] != pin : !S.at[sw])
            return -1;
        const sim_wire *l = &sim_wires[sw][pin ? 0 : S.at[sw]];
        if (l->kind == W_SWITCH) {
            sw = l->sw;
            pin = l->pin;
        } else if (l->kind == W_ATT) {
            pin_of(W_ATT, 0, sw, &sw, &pin);
        } else {
            return l->kind == W_JACK ? l->sw : l->kind == W_METER ? N_JK : l->kind == W_SOURCE ? N_JK + 1 : -1;
        }
    }
    return -1;
}

void sim_trace(int jack, char *out, size_t size)
{
    int sw, pin;
    *out = 0;
    pin_of(W_JACK, jack, -1, &sw, &pin);
    walk_end w = walk(sw, pin, 1e9, out, size);
    size_t n = strlen(out);
    const sim_wire *l = &sim_wires[w.sw][w.pin];
    if (w.kind == W_OHMS)
        snprintf(out + n, size - n, " > %g", (double)l->ohms);
    else if (w.kind < 0 && !w.pin)                  /* the common pin of a switch with every throw off: its data sheet terminates throws */
        snprintf(out + n, size - n, " > COMMON");
    else
        snprintf(out + n, size - n, " > %s", w.kind < 0 ? "TERM" : w.kind == W_JACK ? sim_jack_name[l->sw] : kind_name[w.kind]);
}

/* From the chip's setting to the switches and to its detector: 6 dB in the splitter, and 3 to 6 dB because its outputs have 50 ohm
 * to the supply where the data sheet's figures have a choke. */
#define SRC_DOWN_DB 10.5

static double mw(double dbm) { return pow(10, dbm / 10); }

double sim_meter_dbm(void)
{
    int sw, pin;
    sim_synth y = sim_synth_now();
    double sum = mw(FLOOR_DBM);
    if (y.hz > 0 && pin_of(W_SOURCE, 0, -1, &sw, &pin)) {
        walk_end w = walk(sw, pin, y.hz, NULL, 0);
        double db = S.mm[sw][pin] * between(sim_mm_loss, y.hz) * S.loss_is + w.db;
        sum += mw(y.dbm + S.source_level - SRC_DOWN_DB - (w.kind == W_METER ? db : LEAK_DB));
    }
    for (int j = 0; j < N_JK; j++)
        if (isfinite(S.rf_dbm[j]) && pin_of(W_JACK, j, -1, &sw, &pin)) {
            walk_end w = walk(sw, pin, S.rf_hz, NULL, 0);
            double db = w.db + (between(sim_jack_loss, S.rf_hz) + S.mm[sw][pin] * between(sim_mm_loss, S.rf_hz)) * S.loss_is;
            sum += mw(S.rf_dbm[j] - (w.kind == W_METER ? db : LEAK_DB));
        }
    return 10 * log10(sum);
}

static walk_end from_source(double hz)
{
    int sw = 0, pin = 0;
    pin_of(W_SOURCE, 0, -1, &sw, &pin);
    walk_end w = walk(sw, pin, hz, NULL, 0);
    double db = S.mm[sw][pin] * between(sim_mm_loss, hz) * S.loss_is, ns = S.mm[sw][pin] / SIM_MM_PER_NS * S.delay_is;
    w.db += db;
    w.ns += ns;
    w.back *= both_ways(db, ns, hz);
    return w;
}

double sim_way(double hz, double *db, double *ns)
{
    walk_end w = from_source(hz);
    *db = w.db;
    *ns = w.ns;
    return w.gamma;
}

double sim_reflectometer_dbm(void)
{
    sim_synth y = sim_synth_now();
    return y.hz <= 0 ? FLOOR_DBM : y.dbm + S.source_level - SRC_DOWN_DB + 20 * log10(cabs(1 + 0.5 * from_source(y.hz).back));
}

/* The AD8317 by the two output voltages its data sheet (Rev. D, table 1) gives at each frequency, for -10 and -40 dBm: the
 * firmware goes by the slope and the intercept, which say the same thing another way. (At 1.9 GHz the second is printed for -35 dBm,
 * which does not go with the slope beside it; -40 does.) Behind the pad as the circuit's resistors make it. */
double sim_detector_volts(double dbm, double hz)
{
    static const double v[][3] = {{0.9, 0.58, 1.27}, {1.9, 0.54, 1.21}, {2.2, 0.53, 1.20}, {3.6, 0.47, 1.16}, {5.8, 0.59, 1.27}, {8.0, 0.70, 1.39}};
    double g = hz / 1e9, a = v[0][1], b = v[0][2], pad = sim_pad[0][1];
    for (int i = 1; i < 6; i++)
        if (g > v[i - 1][0]) {
            double k = fmin(1, (g - v[i - 1][0]) / (v[i][0] - v[i - 1][0]));
            a = v[i - 1][1] + k * (v[i][1] - v[i - 1][1]);
            b = v[i - 1][2] + k * (v[i][2] - v[i - 1][2]);
            pad = sim_pad[i - 1][1] + k * (sim_pad[i][1] - sim_pad[i - 1][1]);
        }
    double p = fmax(-58, fmin(2, dbm - pad));       /* it flattens out at both ends */
    return a + (b - a) * (-10 - p) / 30;
}
