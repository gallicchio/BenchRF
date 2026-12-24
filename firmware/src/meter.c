#include "meter.h"
#include <string.h>
#include "adc.h"
#include "detector.h"
#include "errors.h"
#include "hal.h"
#include "setup.h"
#include "util.h"

double meter_hz;
float meter_correction[N_PORT + 1];

#define READINGS 32
#define SETTLE_US 200               /* the detector's own filter (1 nF at CLPF) and the 10 us of 1k and 10 nF behind it */

void meter_reset(void)
{
    meter_hz = 0;
    memset(meter_correction, 0, sizeof meter_correction);
    limit_meter_dbm = METER_LIMIT_DBM;
}

static void leave(void)
{
    setup s = *setup_now();
    int port = s.meter;
    char t[24];
    s.meter = 0;
    if (!setup_apply_internal(&s))                  /* the chain has failed as well: then it is everything, by the way that needs no chain */
        setup_off();
    err(E_METER_LEFT, "more than %s dBm at the meter from port %d", fmt_fixed(t, limit_meter_dbm, 1), port);
}

static bool too_much(void)
{
    float v, limit = detector_guard_volts(limit_meter_dbm, meter_hz);
    /* a second look, for one bad conversion; an ADC that does not answer cannot protect the meter either, so it counts */
    for (int i = 0; i < 2; i++)
        if (adc_read(ADC_DET_METER, 0, 1, &v) && v >= limit)
            return false;
    return true;
}

void meter_guard(void)
{
    static bool busy;
    if (busy || !setup_now()->meter)
        return;
    busy = true;
    if (too_much())
        leave();
    busy = false;
}

bool meter_read(double hz, float *dbm, int *range)
{
    float v;
    int port = setup_now()->meter;
    if (!port)
        return err(E_CONFLICT, "the meter is at no port");
    double was = meter_hz;
    meter_hz = hz;                                  /* the limit is looked at with what is known of the signal */
    hal_delay_us(SETTLE_US);
    meter_guard();
    bool there = setup_now()->meter && adc_read(ADC_DET_METER, 0, READINGS, &v);
    meter_guard();
    meter_hz = was;
    if (!setup_now()->meter)
        return false;                               /* the guard has said why */
    if (!there)
        return err(E_HARDWARE, "the meter's ADC does not answer");
    if (!setup_no_gap())                            /* after the guard, which must not wait for it */
        return false;
    *dbm = detector_dbm(v, hz, range) + port_loss_db(port, hz) + meter_correction[port];
    return true;
}

bool meter_visit(int port, double hz, float *dbm, int *range)
{
    setup was = *setup_now(), s = was;
    if (was.meter == port)
        return meter_read(hz, dbm, range);
    s.meter = (uint8_t)port;
    double known = meter_hz;
    meter_hz = hz;
    bool ok = setup_apply_internal(&s) && meter_read(hz, dbm, range);
    meter_hz = known;
    was.meter = was.meter && setup_now()->meter ? was.meter : 0;     /* if it had to be taken off, it does not go back on */
    if (setup_now()->meter && !setup_apply_internal(&was)) {
        setup_off();                                /* a meter that cannot be taken away again */
        ok = false;
    }
    return ok;
}

int meter_listen(const setup *with, float *dbm)
{
    setup was = *setup_now();
    float v, limit = detector_guard_volts(RF_LIMIT_DBM, 0);
    if (!setup_fits(with))
        return RF_NOT_FREE;
    bool ok = setup_apply_internal(with);
    hal_delay_us(SETTLE_US);
    ok = ok && adc_read(ADC_DET_METER, 0, READINGS, &v);
    if (!setup_apply_internal(&was)) {
        setup_off();
        return RF_FAILED;
    }
    if (!ok)
        return RF_FAILED;
    *dbm = detector_dbm(v, 1e9, &(int){0});
    return v < limit ? RF_HEARD : RF_QUIET;
}
