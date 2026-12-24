#include "selftest.h"
#include <math.h>
#include <string.h>
#include "adc.h"
#include "board.h"
#include "board_pins.h"
#include "detector.h"
#include "errors.h"
#include "flashdev.h"
#include "hal.h"
#include "judge.h"
#include "meter.h"
#include "setup.h"
#include "source.h"
#include "store.h"
#include "switches.h"
#include "synth.h"

const char *const result_name[N_RESULT] = {"UNREACHABLE", "UNTESTED", "PASS", "FAIL", "SUSPECT"};
const char *const part_name[N_PART] = {"CHAIN", "ADC", "TEMPERATURE", "FLASH", "USB", "SOURCE"};

uint8_t selftest_result[N_SWITCH][9], selftest_part[N_PART];
board_fit selftest_fit;

#define ST_POWER 3                  /* +5 dBm at the chip */
/* USB 2.0 leaves a device 4.40 V at the least, and the board's own 0.47 ohm takes up to 0.16 V of it before the tap (gen/circuit.py, R908) */
#define USB_LEAST_V 4.2f
#define USB_MOST_V 5.6f
#define REF_SET SET_SELFTEST
#define REF_NAME "REFERENCE"

typedef struct {
    uint32_t plan;
    int16_t y[ST_STEPS][ST_NF];     /* thousandths of a dB: ST_THROUGH the meter over the reflectometer, others against the base */
} readings;

static readings got, ref;
static bool done, swept;                 /* it has run; and measured everything that it was to measure */
static uint8_t still[N_SWITCH];
static uint8_t outcome[ST_STEPS];        /* judge.h: S_ */

void selftest_init(void)
{
    done = swept = false;
    memset(still, 0, sizeof still);
}

bool selftest_done(void) { return done; }
int selftest_still(int sw) { return still[sw]; }
bool selftest_unclear(int step) { return swept && outcome[step] == S_UNCLEAR; }

bool selftest_learned(void)
{
    const file *f = store_find(REF_SET, REF_NAME);
    if (!f || f->kind != K_BLOB || f->data_len != sizeof ref || !store_check(f))
        return false;
    store_read(f, f->comment_len, &ref, sizeof ref);
    return ref.plan == st_plan_id;
}

/* ---- measuring */

static bool level(int kind, double hz, float *dbm)
{
    float v;
    int range;
    if (!adc_read(kind, 0, 16, &v))
        return false;
    *dbm = detector_dbm(v, hz, &range);
    return true;
}

/* The jack with a DC tap at which a step ends, or -1. (AUX1 and the expansion jacks have none: nothing is known of what is there.) */
static int end_jack(const st_step *s)
{
    const throw_set *t = &s->path[s->n - 1];
    int use = throw_use[t->sw][t->rf];
    for (int j = 1; j <= N_PORT; j++)
        if (t->sw == sw_E[j] && use == U_JACK)
            return jack_of_port[j];
    for (int i = 1; i <= N_INST; i++)
        if ((t->sw == sw_M[i] && use == U_JACK) || (sw_M[i] == SW_NONE && t->sw == sw_T[i]))
            return jack_of_end[i];
    return -1;
}

static bool rf_in[N_JACK];                          /* RF comes in at the jack: the source must not be connected to it */

/* The meter at every jack that it can reach, one after another: the board ports, and instruments 2 to 4 by port 1, its THRU and port 2. Instrument 1
 * has the meter's own place. */
static void listen_everywhere(void)
{
    float dbm;
    memset(rf_in, 0, sizeof rf_in);
    for (int j = 1; j <= N_PORT + N_INST - 1; j++) {
        setup s;
        int i = j - N_PORT + 1;
        setup_default(&s);
        s.meter = (uint8_t)j;
        if (j > N_PORT) {
            s.dest[i] = D_B1;
            s.end[1] = s.end[2] = U_THRU;
            s.meter = 2;
        }
        rf_in[j > N_PORT ? jack_of_end[i] : jack_of_port[j]] = meter_listen(&s, &dbm) != RF_QUIET;
    }
}

/* Nothing there, as far as can be told */
static bool is_free(int jack)
{
    float v;
    int what;
    return !rf_in[jack] && dc_read(jack, 4, &v, &what) && what == DC_OPEN;
}

static bool broken_off(int part)
{
    selftest_part[part] = R_FAIL;
    return false;
}

/* Every step at every frequency. A step that ends at a jack in use is left out before its switches move, and one whose jack comes into use
 * meanwhile from then on. False: broken off, and the part that broke it is marked. */
static bool measure(void)
{
    static float base[ST_STEPS];
    static bool left_out[ST_STEPS];
    memset(left_out, 0, sizeof left_out);
    got.plan = st_plan_id;
    for (int f = 0; f < ST_NF; f++) {
        double hz = st_freq_mhz[f] * 1e6;
        if (!synth_tune(&hz, ST_POWER))
            return broken_off(PART_SOURCE);
        for (int i = 0; i < ST_STEPS; i++) {
            const st_step *s = &st_steps[i];
            int jack = end_jack(s);
            left_out[i] = left_out[i] || (jack >= 0 && !is_free(jack));
            if (left_out[i])
                continue;
            uint8_t sw[N_SWITCH] = {0};
            float y = 0, y0 = 0;
            for (int k = 0; k < s->n; k++)
                sw[s->path[k].sw] = s->path[k].rf;
            board_poll();
            if (!synth_is_on())                     /* it has lost its lock since: what was read then is worth nothing */
                return broken_off(PART_SOURCE);
            if (!switches_set(sw))
                return broken_off(PART_CHAIN);
            hal_delay_us(150);
            if (!level(ADC_DET_SOURCE, hz, &y0) || (s->kind == ST_THROUGH && !level(ADC_DET_METER, hz, &y)))
                return broken_off(PART_ADC) || err(E_HARDWARE, "the self-test broke off: an ADC does not answer");
            if (s->kind == ST_THROUGH) {
                y -= y0;
            } else {
                base[i] = y0;
                y = s->base < 0 ? 0 : y0 - base[s->base];
            }
            got.y[i][f] = (int16_t)lrintf(1000 * fmaxf(-32, fminf(32, y)));
        }
    }
    board_poll();
    if (!synth_is_on())
        return broken_off(PART_SOURCE);
    for (int i = 0; i < ST_STEPS; i++) {
        outcome[i] = left_out[i] ? S_SKIPPED : S_PASS;
        if (left_out[i])
            memset(got.y[i], 0, sizeof got.y[i]);
    }
    return true;
}

/* ---- the whole of it */

static void parts(void)
{
    float v;
    uint8_t reg = 0x0f, id[2] = {0, 0};
    memset(selftest_part, R_FAIL, sizeof selftest_part);
    selftest_part[PART_SOURCE] = R_UNTESTED;
    if (switches_test())
        selftest_part[PART_CHAIN] = R_PASS;
    if (hal_i2c(I2C_TEMP, &reg, 1, id, 2) && (id[0] & 15) == 0x01 && id[1] == 0x17)     /* TMP117: 0117h, a revision above */
        selftest_part[PART_TEMP] = R_PASS;
    if (store_present() && flash_probe())
        selftest_part[PART_FLASH] = R_PASS;
    if (adc_read(ADC_RAIL_USB, 0, 8, &v)) {
        int what;
        if (v > USB_LEAST_V && v < USB_MOST_V)
            selftest_part[PART_USB] = R_PASS;
        if (dc_read(jack_of_port[1], 4, &v, &what))    /* the other ADC */
            selftest_part[PART_ADC] = R_PASS;
    } else {
        selftest_part[PART_USB] = R_UNTESTED;
    }
}

static bool source_there(void)
{
    double hz = st_freq_mhz[0] * 1e6;
    float dbm, silent;
    uint8_t off[N_SWITCH] = {0};
    selftest_part[PART_SOURCE] = R_FAIL;
    synth_off();                                    /* the user may have had it on; its supply takes 2 ms to fall */
    hal_delay_us(20000);
    if (!switches_set(off) || !level(ADC_DET_SOURCE, hz, &silent) || !synth_on(&hz, ST_POWER))
        return false;
    /* The chip's number is read back through its MUX pin, by a sequence in which the data sheet leaves a clock in doubt and on a pin
     * that nothing else needs. So it stops nothing: it is said, and it says more about a source that is silent. */
    bool numbered = synth_die() == 7;
    hal_delay_us(500);
    /* About -4 to -7 dBm are due here, and one AD8317 differs from the next by +6 to -3 dB (its intercept, 12 to 21 dBm): what
     * counts is that the detector hears the source at all. Too little of it, and the readings that follow would be noise. */
    if (!level(ADC_DET_SOURCE, hz, &dbm) || dbm < -20 || dbm < silent + 10)
        return err(E_HARDWARE, numbered ? "the source's detector does not hear it" : "the source's chip does not give its number, nor does its detector hear it");
    if (!numbered)
        err(E_HARDWARE, "the source's chip does not give its number; its detector hears it: the test goes on");
    selftest_part[PART_SOURCE] = R_PASS;
    return true;
}

int selftest_run(void)
{
    setup was = *setup_now(), none;
    int bad = 0;
    swept = false;
    bool learned = selftest_learned();
    done = true;
    memset(still, 0, sizeof still);
    memset(outcome, S_SKIPPED, sizeof outcome);
    selftest_fit = (board_fit){1, 1, ST_SWITCH_NS, 0, 0};
    for (int s = 0; s < N_SWITCH; s++)
        for (int rf = 0; rf <= 8; rf++)
            selftest_result[s][rf] = st_reach[s][rf] ? R_UNTESTED : R_UNREACHABLE;
    setup_default(&none);
    setup_apply_internal(&none);
    parts();
    if (selftest_part[PART_ADC] == R_PASS && selftest_part[PART_CHAIN] == R_PASS) {
        listen_everywhere();
        swept = source_there() && measure();
    }
    synth_off();
    if (swept) {
        judge_fit(got.y, outcome, &selftest_fit);
        judge(got.y, learned ? ref.y : NULL, &selftest_fit, outcome, still);
    }
    /* From wherever the self-test left the switches to nothing connected, and from there to what the user had, if that would be allowed now: seconds
     * have gone by, and what was forced then was not forced for ever */
    if (!setup_apply_internal(&none))
        setup_off();
    if (!setup_apply(&was, false))
        err(E_NOT_BACK, "nothing is connected after the self-test");
    for (int s = 0; s < N_SWITCH; s++)
        for (int rf = 1; rf <= 8; rf++)
            bad += selftest_result[s][rf] == R_FAIL || selftest_result[s][rf] == R_SUSPECT;
    for (int p = 0; p < N_PART; p++)
        bad += selftest_part[p] == R_FAIL;
    for (int i = 0; i < ST_STEPS; i++)
        bad += selftest_unclear(i);
    if (bad == 0)                                   /* a test that has tested nothing has not passed */
        for (int p = 0; p < N_PART; p++)
            bad += selftest_part[p] != R_PASS;
    return bad || swept ? bad : 1;
}

bool selftest_learn(bool force)
{
    int bad = selftest_run();
    if (!swept)
        return err(E_SELFTEST, "it broke off: there are no readings to keep");
    for (int i = 0; i < ST_STEPS; i++) {
        if (outcome[i] == S_UNCLEAR)
            return err(E_SELFTEST, "no switch explains the reading of step %d: nothing was stored", i);
        if (outcome[i] == S_SKIPPED && st_steps[i].kind != ST_BASE)
            return err(E_SELFTEST, "%s %s was left out, its jack is in use: nothing was stored", switch_name[st_steps[i].path[st_steps[i].n - 1].sw],
                       use_name[throw_use[st_steps[i].path[st_steps[i].n - 1].sw][st_steps[i].path[st_steps[i].n - 1].rf]]);
    }
    if (bad && !force)
        return err(E_SELFTEST, "%d failures: nothing was stored; FORCE stores anyway", bad);
    for (int p = 0; p < N_PART; p++)
        if (selftest_part[p] != R_PASS)
            return err(E_SELFTEST, "%s has not passed: there are no readings", part_name[p]);
    if (!store_begin(REF_SET, REF_NAME))
        return false;
    store_kind(K_BLOB);
    return store_data(&got, sizeof got, ST_STEPS) && store_finish();
}
