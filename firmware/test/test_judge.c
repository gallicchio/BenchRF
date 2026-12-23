/* test_judge.c: the self-test's arithmetic (src/judge.c) against many boards, none of which is the one it computes with: the lines'
 * delay 0.93 to 1.07 and the loss 0.8 to 1.25 of what the layout gives, 0.03 to 0.07 ns through a switch, and every line longer or
 * shorter by up to 3 mm, each by its own amount; and every switch reflects something itself, at a phase that nobody knows. The readings come from sim_rf.c, whose wiring is the netlist's. test_board.py
 * does the same through the whole firmware, on fewer boards. */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "board.h"
#include "judge.h"
#include "selftest.h"
#include "sim.h"
#include "sim_tables.h"

#define NOISE_DB 0.02               /* rms, on every reading */
#define LINES_MM 3.0

sim_state S;
uint8_t selftest_result[N_SWITCH][9];
static double now_hz;
static int16_t y[ST_STEPS][ST_NF], good[ST_STEPS][ST_NF];
static uint8_t still[N_SWITCH];
static board_fit fit;
static int cases;

sim_synth sim_synth_now(void) { return (sim_synth){3.3, now_hz, 5}; }
void board_poll(void) {}

/* ---- boards */

typedef struct { double delay, loss, switch_ns, mm; unsigned seed; } model;

static double any(double lo, double hi) { return lo + (hi - lo) * rand() / RAND_MAX; }

static model board(int k)           /* the eight corners, then anything between them */
{
    if (k < 8)
        return (model){k & 1 ? 1.07 : 0.93, k & 2 ? 1.25 : 0.8, k & 4 ? 0.07 : 0.03, LINES_MM, 7 * (unsigned)k + 1};
    srand((unsigned)k);
    model m = {any(0.93, 1.07), 0, 0, LINES_MM, 7 * (unsigned)k + 1};
    m.loss = any(0.8, 1.25);
    m.switch_ns = any(0.03, 0.07);
    return m;
}

static double closed = 0.07, off = 0.18;    /* what a switch itself reflects: 23 dB and 15 dB, the PE42482's typical return loss */

static void build(model m)
{
    memset(&S, 0, sizeof S);
    S.att[0] = S.att[1] = 31.75;    /* as the self-test has them: nothing comes back through the link */
    for (int s = 0; s < N_SW; s++) {
        S.stuck[s] = -1;
        for (int k = 0; k < 9; k++)
            S.std[s][k] = -1;
    }
    for (int j = 0; j < N_JK; j++) {
        S.dc[j] = NAN;
        S.rf_dbm[j] = -INFINITY;
    }
    sim_rf_model(m.delay, m.loss, m.switch_ns);
    sim_rf_lengths(m.mm, m.seed);
    sim_rf_mismatch(closed, off, m.seed);
}

static double noise(void)
{
    double s = -6;
    for (int i = 0; i < 12; i++)
        s += any(0, 1);
    return s * NOISE_DB;
}

static void set(const st_step *s)
{
    for (int k = 0; k < N_SW; k++)
        S.at[k] = S.stuck[k] >= 0 ? S.stuck[k] : 0;
    for (int k = 0; k < s->n; k++)
        if (S.stuck[s->path[k].sw] < 0)
            S.at[s->path[k].sw] = s->path[k].rf;
}

static void measure(void)           /* as selftest.c does */
{
    static double base[ST_STEPS];
    for (int f = 0; f < ST_NF; f++)
        for (int i = 0; i < ST_STEPS; i++) {
            const st_step *s = &st_steps[i];
            now_hz = (double)st_freq_mhz[f] * 1e6;
            set(s);
            double r = base[i] = sim_reflectometer_dbm() + noise();
            double v = s->kind == ST_THROUGH ? sim_meter_dbm() + noise() - r : s->base < 0 ? 0 : r - base[s->base];
            y[i][f] = (int16_t)lrint(1000 * fmax(-32, fmin(32, v)));
        }
}

/* What :SELFtest:FAILures? would say */
static uint8_t outcome[ST_STEPS];

static const char *verdict(bool learned)
{
    static char t[4000];
    size_t n = 0;
    memset(outcome, S_PASS, sizeof outcome);
    memset(still, 0, sizeof still);
    for (int s = 0; s < N_SWITCH; s++)
        for (int rf = 0; rf <= 8; rf++)
            selftest_result[s][rf] = st_reach[s][rf] ? R_UNTESTED : R_UNREACHABLE;
    judge_fit(y, outcome, &fit);
    judge(y, learned ? good : NULL, &fit, outcome, still);
    *t = 0;
    for (int s = 0; s < N_SWITCH; s++)
        for (int rf = 0; rf <= 8; rf++) {
            int r = rf ? selftest_result[s][rf] : still[s];
            if (rf && still[s])
                break;
            if (r == R_FAIL || r == R_SUSPECT)
                n += (size_t)snprintf(t + n, sizeof t - n, "%s%s %s%s", n ? "," : "", switch_name[s], rf ? use_name[throw_use[s][rf]] : "STILL",
                                      r == R_SUSPECT ? "?" : "");
        }
    for (int i = 0; i < ST_STEPS; i++)
        if (outcome[i] == S_UNCLEAR)
            n += (size_t)snprintf(t + n, sizeof t - n, "%sSTEP %d", n ? "," : "", i);
    cases++;
    return n ? t : "NONE";
}

static void check(bool ok, model m, const char *what, const char *got)
{
    if (ok)
        return;
    printf("FAILED on a board with delay %.3f, loss %.2f, %.3f ns a switch, lines +-%g mm (seed %u): %s: %s\n", m.delay, m.loss, m.switch_ns, m.mm,
           m.seed, what, got);
    exit(1);
}

/* ---- faults */

static int sw_of(const char *name)
{
    for (int s = 0; s < N_SWITCH; s++)
        if (!strcmp(name, switch_name[s]))
            return s;
    abort();
}

static const struct { const char *sw; int at; const char *says; } stuck[] = {
    {"P3", 0, "P3 STILL?,E3 STILL?"}, {"E3", 0, "P3 STILL?,E3 STILL?"}, {"E3", 2, "E3 STILL"}, {"P6", 7, "P6 STILL"},
    {"E8", 5, "P8 STILL?,E8 STILL?"}, {"T1", 0, "T1 STILL?,M1 STILL?"}, {"T2", 4, "T2 STILL"}, {"T3", 0, "T3 STILL"}, {"T4", 5, "T4 STILL"},
    {"X4", 0, "T4 X?,X4 STILL?"}, {"M1", 0, "T1 STILL?,M1 STILL?"}, {"M4", 0, "T4 STILL?,M4 SOURCE?"}};

static const struct { const char *sw; int rf; double ohms; const char *says; } wrong[] = {
    {"E3", 3, 1e9, "E3 SHORT"}, {"P5", 6, 0, "P5 OPEN"}, {"X4", 8, 0, "X4 R100"}, {"E6", 2, 1e9, "E6 R25"}, {"E2", 1, 1e9, "E2 LOAD"},
    {"M1", 8, 0, "M1 LOAD"}, {"P1", 1, 0, "P1 LOAD"}, {"P8", 3, 200, "P8 SHORT"}, {"M1", 4, 1e9, "M1 SHORT"}};
enum { N_STUCK = sizeof stuck / sizeof *stuck, N_WRONG = sizeof wrong / sizeof *wrong };

/* The ohms of what is built in at a throw; negative: no standard */
static double as_built(int s, int rf)
{
    int u = throw_use[s][rf];
    return !st_reach[s][rf] ? -1 : u == U_SHORT || u == U_SHORT2 ? 0 : u == U_OPEN || u == U_OPEN2 ? 1e9 : u == U_LOAD ? 49.9 : u == U_R100 ? 100
           : u == U_R25 ? 24.9 : -1;
}

/* A wrong standard that computed values can tell. Not a LOAD of 200 ohm: that is 0.6, and a good one may show 0.45 */
static bool far_apart(double a, double b) { return fabs((a - 50) / (a + 50) - (b - 50) / (b + 50)) > 0.61; }

/* One switch, or one throw of one switch, has a fault. Nothing else may be called bad, only "?", and then this one too */
static bool fair(int s, int rf)
{
    bool found = false, doubt = false;
    for (int k = 0; k < N_SWITCH; k++)
        for (int r = 1; r <= 8; r++) {
            int x = selftest_result[k][r];
            if (x == R_FAIL && (k != s || (rf && r != rf)))
                return false;
            doubt |= x == R_SUSPECT;
            found |= (x == R_FAIL || x == R_SUSPECT) && k == s && (!rf || r == rf);
        }
    return found && !(rf && doubt);
}

int main(int argc, char **argv)
{
    int boards = 14, others = argc > 1 ? atoi(argv[1]) : 300;
    char what[80];

    /* What the tables give each step against the way through the netlist. The fit makes up for a line that is left out of all of
     * them, so nothing below would show it */
    build((model){1, 1, (double)ST_SWITCH_NS, 0, 0});
    for (int i = 0; i < ST_STEPS; i++) {
        const st_step *s = &st_steps[i];
        double db[2], ns, end;
        if (s->kind == ST_BASE || throw_use[s->path[s->n - 1].sw][s->path[s->n - 1].rf] == U_LINK)
            continue;                               /* a link's way goes on into the attenuators, and nothing comes back */
        set(s);
        sim_way((double)LOSS_F1_GHZ * 1e9, &db[0], &ns);
        end = sim_way((double)LOSS_F2_GHZ * 1e9, &db[1], &ns);
        ns -= (double)s->ns + s->n * (double)ST_SWITCH_NS;
        /* 0.007 ns: a jack's own length is an estimate in the tables and another here. A meter's end is 50 ohm and more or less */
        if (fabs(ns) > 0.007 || fabs(db[0] - (double)s->db[0]) > 0.01 || fabs(db[1] - (double)s->db[1]) > 0.02
            || fabs(end - s->gamma / 100.0) > 0.06) {
            printf("FAILED: step %d of st_steps, which ends at %s %s: the netlist's way is %.4f ns longer, and has %.2f and %.2f dB and not %.2f and %.2f\n",
                   i, switch_name[s->path[s->n - 1].sw], use_name[throw_use[s->path[s->n - 1].sw][s->path[s->n - 1].rf]], ns, db[0], db[1],
                   (double)s->db[0], (double)s->db[1]);
            return 1;
        }
    }

    /* the delay's scale, where every line is as long as drawn: a number for the first board */
    double worst = 0;
    for (int k = 0; k < 40; k++) {
        model m = board(k);
        m.mm = 0;
        build(m);
        measure();
        check(!strcmp(verdict(false), "NONE"), m, "nothing is wrong, but it says", verdict(false));
        worst = fmax(worst, fabs((double)fit.delay - m.delay));
        snprintf(what, sizeof what, "%.3f, %.2f, %.3f", (double)fit.delay, (double)fit.loss, (double)fit.switch_ns);
        check(fabs((double)fit.delay - m.delay) < 0.04 && fabs((double)fit.loss - m.loss) < 0.07 && fit.used >= fit.of - 4, m, "the fit", what);
    }

    double sum = 0;
    for (int k = 0; k < others; k++) {              /* good boards */
        model m = board(k);
        build(m);
        measure();
        const char *v = verdict(false);
        check(!strcmp(v, "NONE"), m, "nothing is wrong, but it says", v);
        sum += pow((double)fit.delay - m.delay, 2);
    }

    for (int k = 0; k < boards; k++) {              /* the faults that test_board.py plants */
        model m = board(k);
        build(m);
        measure();
        memcpy(good, y, sizeof y);
        for (int i = 0; i < N_STUCK + N_WRONG; i++) {
            bool w = i >= N_STUCK;
            const char *says = w ? wrong[i - N_STUCK].says : stuck[i].says;
            build(m);
            if (w)
                S.std[sw_of(wrong[i - N_STUCK].sw)][wrong[i - N_STUCK].rf] = wrong[i - N_STUCK].ohms;
            else
                S.stuck[sw_of(stuck[i].sw)] = stuck[i].at;
            measure();
            for (int learned = 0; learned < 2; learned++) {
                const char *v = verdict(learned);
                snprintf(what, sizeof what, "%s stuck at %d or wrong, %s: \"%s\" is what it should say, not", w ? wrong[i - N_STUCK].sw : stuck[i].sw,
                         w ? wrong[i - N_STUCK].rf : stuck[i].at, learned ? "learned" : "computed", says);
                /* learned readings may say more than that: which of two in a row it is, by what the LOAD shows */
                check(!strcmp(v, says) || (learned && fair(sw_of(w ? wrong[i - N_STUCK].sw : stuck[i].sw), w ? wrong[i - N_STUCK].rf : 0)), m, what, v);
            }
        }
    }

    static const int some[] = {0, 3, 5, 6, 8, 9};   /* opposite corners and two others: every fault there can be */
    int silent = 0;
    for (unsigned b = 0; b < sizeof some / sizeof *some; b++)
        for (int s = 0; s < N_SWITCH; s++)
            for (int rf = 0; rf <= 8; rf++) {
                model m = board(some[b]);
                int reach = 0;
                for (int r = 1; r <= 8; r++)
                    reach += st_reach[s][r];
                build(m);
                S.stuck[s] = rf;
                measure();
                const char *v = verdict(false);
                snprintf(what, sizeof what, "%s stays at %d", switch_name[s], rf);
                if (reach == 1 && st_reach[s][rf]) {        /* at the only throw that the source gets to: it cannot show */
                    check(!strcmp(v, "NONE"), m, what, v);
                    silent++;
                } else {
                    check(fair(s, 0), m, what, v);
                }
                for (int o = 0; o < 3; o++) {
                    double ohms = o == 0 ? 0 : o == 1 ? 1e9 : 200, is = as_built(s, rf);
                    if (!rf || is < 0 || !far_apart(is, ohms))
                        continue;
                    build(m);
                    S.std[s][rf] = ohms;
                    measure();
                    v = verdict(false);
                    snprintf(what, sizeof what, "%s %s is %g ohm", switch_name[s], use_name[throw_use[s][rf]], ohms);
                    check(fair(s, rf), m, what, v);
                }
            }

    /* Every step's reading wrong by itself, all others as they should be: one frequency of a way to the meter, no reflection where there should
     * be a full one, its neighbour's full one where there should be a small one or none. No one fault of a switch need look like that, and it
     * must be a failure all the same */
    int unclear = 0;
    for (int k = 0; k < 4; k++)
        for (int i = 0; i < ST_STEPS; i++) {
            if (st_steps[i].kind == ST_BASE)
                continue;
            model m = board(k);
            build(m);
            measure();
            memcpy(good, y, sizeof y);
            int near = -1;
            for (int j = 0; j < ST_STEPS; j++)
                if (st_steps[j].base == st_steps[i].base && abs(st_steps[j].gamma) == 100)
                    near = j;
            bool full = st_steps[i].kind == ST_REFLECT && abs(st_steps[i].gamma) == 100;
            if (st_steps[i].kind != ST_THROUGH && !full && near < 0)
                continue;
            for (int f = 0; f < ST_NF; f++)
                y[i][f] = (int16_t)(full ? 0 : st_steps[i].kind == ST_THROUGH ? y[i][f] - (f == k ? 10000 : 0) : good[near][f]);
            for (int learned = 0; learned < 2; learned++) {
                const char *v = verdict(learned);
                snprintf(what, sizeof what, "step %d alone is wrong, %s, and it says", i, learned ? "learned" : "computed");
                check(strcmp(v, "NONE") && (outcome[i] == S_FAIL || outcome[i] == S_UNCLEAR), m, what, v);
                unclear += outcome[i] == S_UNCLEAR;
            }
        }
    if (!unclear) {                                 /* or the plan has changed so that every step alone proves some throw */
        puts("FAILED: no step is without a throw of its own: this test has tested nothing");
        return 1;
    }

    for (int k = 0; k < 60; k++) {                  /* ten wrong standards at once: they must not pull at the fit */
        model m = board(k);
        bool bad[N_SWITCH][9] = {{false}};
        build(m);
        measure();
        verdict(false);
        float delay = fit.delay, loss = fit.loss;
        for (int n = 0; n < 10;) {
            int s = rand() % N_SWITCH, rf = 1 + rand() % 8;
            double is = as_built(s, rf), ohms = is > 60 ? 0 : 1e9;
            if (is < 0 || bad[s][rf])
                continue;
            S.std[s][rf] = ohms;
            bad[s][rf] = true;
            n++;
        }
        measure();
        const char *v = verdict(false);
        for (int s = 0; s < N_SWITCH; s++)
            for (int rf = 1; rf <= 8; rf++)
                check((selftest_result[s][rf] == R_FAIL) == bad[s][rf] && selftest_result[s][rf] != R_SUSPECT, m, "ten standards are wrong", v);
        snprintf(what, sizeof what, "%.3f and not %.3f", (double)fit.delay, (double)delay);
        check(fabsf(fit.delay - delay) < 0.025f && fabsf(fit.loss - loss) < 0.03f, m, "ten wrong standards moved the fit", what);
    }

    printf("judge: %d verdicts are right; the delay scale is within %.3f with the lines as drawn, within %.3f rms with each off by up to %g mm;\n"
           "       a switch that stays at the only throw in reach does not show (%d kinds)\n", cases, worst, sqrt(sum / others), LINES_MM,
           silent / (int)(sizeof some / sizeof *some));
    return 0;
}
