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
#define REF_SET "SELFTEST"
#define REF_NAME "REFERENCE"

typedef struct {
    uint32_t plan;
    int16_t y[ST_STEPS][ST_NF];     /* thousandths of a dB: ST_THROUGH the meter over the reflectometer, others against the base */
} readings;

static readings got, ref;
static bool done;
static uint8_t still[N_SWITCH];
static uint8_t outcome[ST_STEPS];        /* judge.h: S_ */

void selftest_init(void)
{
    done = false;
    memset(still, 0, sizeof still);
}

bool selftest_done(void) { return done; }
int selftest_still(int sw) { return still[sw]; }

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

static bool to_jack(const st_step *s, int *jack)
{
    const throw_set *t = &s->path[s->n - 1];
    int use = throw_use[t->sw][t->rf];
    *jack = -1;
    for (int j = 1; j <= N_PORT; j++)
        if (t->sw == sw_E[j] && use == U_JACK)
            *jack = jack_of_port[j];
    for (int i = 1; i <= N_INST; i++)
        if ((t->sw == sw_M[i] && use == U_JACK) || (sw_M[i] == SW_NONE && t->sw == sw_T[i]))
            *jack = jack_of_end[i];
    return *jack >= 0;
}

static bool rf_in[N_PORT + 1];                      /* RF comes in at the jack: the source must not be connected to it */

static bool measure(void)
{
    static float base[ST_STEPS];
    static bool busy[N_JACK];
    bool ok = true;
    got.plan = st_plan_id;
    for (int j = 0; j < N_JACK; j++) {
        float v;
        bool open;
        busy[j] = false;
        for (int j2 = 1; j2 <= N_PORT; j2++)
            busy[j] |= jack_of_port[j2] == j;
        for (int i = 1; i <= N_INST; i++)
            busy[j] |= jack_of_end[i] == j;
        busy[j] = busy[j] && !(dc_read(j, &v, &open) && open);
        for (int j2 = 1; j2 <= N_PORT; j2++)
            busy[j] |= jack_of_port[j2] == j && rf_in[j2];
    }
    for (int f = 0; f < ST_NF && ok; f++) {
        double hz = st_freq_mhz[f] * 1e6;
        if (!synth_tune(&hz, ST_POWER))
            return false;
        for (int i = 0; i < ST_STEPS && ok; i++) {
            const st_step *s = &st_steps[i];
            uint8_t sw[N_SWITCH] = {0};
            float y = 0, y0 = 0;
            for (int k = 0; k < s->n; k++)
                sw[s->path[k].sw] = s->path[k].rf;
            board_poll();
            if (!switches_set(sw)) {
                selftest_part[PART_CHAIN] = R_FAIL;
                return false;
            }
            hal_delay_us(150);
            ok = level(ADC_DET_SOURCE, hz, &y0) && (s->kind != ST_THROUGH || level(ADC_DET_METER, hz, &y));
            if (s->kind == ST_THROUGH) {
                y -= y0;
            } else {
                base[i] = y0;
                y = s->base < 0 ? 0 : y0 - base[s->base];
            }
            got.y[i][f] = (int16_t)lrintf(1000 * fmaxf(-32, fminf(32, y)));
        }
    }
    if (!ok)
        selftest_part[PART_ADC] = R_FAIL;
    for (int i = 0; i < ST_STEPS; i++) {
        int j;
        outcome[i] = to_jack(&st_steps[i], &j) && busy[j] ? S_SKIPPED : S_PASS;
    }
    return ok;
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
        bool open;
        if (v > 4.4f && v < 5.6f)
            selftest_part[PART_USB] = R_PASS;
        if (dc_read(jack_of_port[1], &v, &open))    /* the other ADC */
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
    if (synth_die() != 7)
        return err(E_HARDWARE, "the source's chip does not give its number");
    hal_delay_us(500);
    /* About -4 to -7 dBm are due here, and one AD8317 differs from the next by +6 to -3 dB (its intercept, 12 to 21 dBm): what
     * counts is that the detector hears the source at all. Too little of it, and the readings that follow would be noise. */
    if (!level(ADC_DET_SOURCE, hz, &dbm) || dbm < -20 || dbm < silent + 10)
        return err(E_HARDWARE, "the source's detector does not hear it");
    selftest_part[PART_SOURCE] = R_PASS;
    return true;
}

int selftest_run(void)
{
    setup was = *setup_now(), none;
    int bad = 0;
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
    for (int j = 1; j <= N_PORT; j++) {
        float dbm;
        rf_in[j] = selftest_part[PART_ADC] == R_PASS && selftest_part[PART_CHAIN] == R_PASS && meter_listen(&none, j, &dbm) != RF_QUIET;
    }
    bool read = selftest_part[PART_ADC] == R_PASS && selftest_part[PART_CHAIN] == R_PASS && source_there() && measure();
    synth_off();
    if (read) {
        judge_fit(got.y, outcome, &selftest_fit);
        judge(got.y, learned ? ref.y : NULL, &selftest_fit, outcome, still);
    }
    /* From wherever the self-test left the switches to everything off, and from there to what the user had */
    uint8_t off[N_SWITCH] = {0};
    if (switches_set(off))
        setup_apply_internal(&was);
    for (int s = 0; s < N_SWITCH; s++)
        for (int rf = 1; rf <= 8; rf++)
            bad += selftest_result[s][rf] == R_FAIL || selftest_result[s][rf] == R_SUSPECT;
    for (int p = 0; p < N_PART; p++)
        bad += selftest_part[p] == R_FAIL;
    if (bad == 0)                                   /* a test that has tested nothing has not passed */
        for (int p = 0; p < N_PART; p++)
            bad += selftest_part[p] != R_PASS;
    return bad;
}

bool selftest_learn(bool force)
{
    int bad = selftest_run();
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
