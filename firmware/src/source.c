#include "source.h"
#include "adc.h"
#include "board_tables.h"
#include "detector.h"
#include "errors.h"
#include "setup.h"
#include "synth.h"
#include "hal.h"

static double hz;
static int power;

void source_init(void)
{
    hz = 1e9;
    power = 0;
}

void source_reset(void)
{
    synth_off();
    source_init();
}

double source_hz(void) { return synth_nearest(hz); }
int source_power(void) { return power; }

bool source_state(bool on, bool force)
{
    double f = hz;
    if (on)
        return (synth_is_on() || force || setup_source_ok()) && synth_on(&f, power);
    synth_off();
    return true;
}

bool source_set(double f, int p)
{
    double g = f;
    if (synth_is_on() && !synth_tune(&g, p))
        return false;
    hz = f;
    power = p;
    return true;
}

bool source_reflectometer(float *dbm, int *range)
{
    float v;
    if (!synth_is_on())
        return err(E_CONFLICT, "the source is off");
    hal_delay_us(200);
    if (!adc_read(ADC_DET_SOURCE, 0, 32, &v))
        return err(E_HARDWARE, "the source's ADC does not answer");
    *dbm = detector_dbm(v, hz, range);
    return true;
}
