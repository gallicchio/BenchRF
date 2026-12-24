#include "dczero.h"
#include <math.h>
#include <string.h>
#include "adc.h"
#include "board_tables.h"
#include "errors.h"
#include "store.h"
#include "util.h"

#define SET SET_BOARD
#define NAME "DCZERO"
#define TAPS (N_PORT + N_INST)

typedef struct { uint8_t addr, channel, spare[2]; float volts; } zero;     /* by the ADC's pin, which no table can renumber */

void dczero_load(void)
{
    zero z[TAPS];
    const file *f = store_find(SET, NAME);
    memset(dc_zero, 0, N_JACK * sizeof *dc_zero);
    if (!f || f->kind != K_BLOB || f->data_len != sizeof z || !store_check(f))
        return;
    store_read(f, f->comment_len, z, sizeof z);
    for (int i = 0; i < N_ADC_CHANNEL; i++)
        for (int k = 0; k < TAPS; k++)
            if (adc_channels[i].kind == ADC_DC && z[k].addr == adc_channels[i].addr && z[k].channel == adc_channels[i].channel)
                dc_zero[adc_channels[i].jack] = z[k].volts;
}

bool dczero_store(void)
{
    zero z[TAPS];
    int n = 0;
    char t[24];
    memset(z, 0, sizeof z);
    for (int i = 0; i < N_ADC_CHANNEL && n < TAPS; i++) {
        const adc_channel *c = &adc_channels[i];
        float v;
        if (c->kind != ADC_DC)
            continue;
        if (!adc_read(ADC_DC, c->jack, 64, &v))
            return err(E_HARDWARE, "the ADC does not answer");
        if (fabsf(v - DC_OPEN_V) > DC_OPEN_BAND_V)
            return err(E_DC, "%s reads %s V and not what an empty jack does: unplug everything", jack_name[c->jack], fmt_fixed(t, v, 2));
        z[n++] = (zero){c->addr, c->channel, {0, 0}, v - DC_OPEN_V};
    }
    if (!store_begin(SET, NAME))
        return false;
    store_kind(K_BLOB);
    if (!store_data(z, sizeof z, TAPS) || !store_finish())
        return false;
    dczero_load();
    return true;
}

bool dczero_clear(void)
{
    if (store_find(SET, NAME) && !store_delete(SET, NAME))
        return false;
    dczero_load();
    return true;
}
