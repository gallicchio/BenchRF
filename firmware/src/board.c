#include "board.h"
#include "dczero.h"
#include "adc.h"
#include "atten.h"
#include "board_pins.h"
#include "commands.h"
#include "errors.h"
#include "hal.h"
#include "lists.h"
#include "meter.h"
#include "panel.h"
#include "selftest.h"
#include "setup.h"
#include "source.h"
#include "store.h"
#include "switches.h"
#include "synth.h"

void board_wait_us(uint32_t us)
{
    uint64_t end = hal_us() + us, t;
    while ((t = hal_us()) < end) {
        hal_delay_us(end - t > 200 ? 200 : (uint32_t)(end - t));
        board_poll();
    }
}

void board_poll(void)
{
    hal_poll();
    meter_guard();
}

void board_init(void)
{
    setup s;
    synth_init();                                   /* first the lines that may hurt: the unpowered synthesizer's */
    hal_pin_out(PIN_TRIG_OUT, false);
    atten_init();
    switches_init();
    setup_default(&s);
    setup_apply_internal(&s);
    adc_init();
    if (!adc_ok())
        err(E_HARDWARE, "an ADC does not answer on I2C");
    if (!store_mount())
        err(E_STORAGE, "the calibration flash does not answer");
    dczero_load();
    source_init();
    meter_reset();
    limit_dc_v = 0.5f;
    list_reset();
    panel_init();
    selftest_init();
}

void board_reset(void)
{
    setup s;
    list_reset();
    source_reset();
    setup_default(&s);
    setup_apply_internal(&s);
    meter_reset();
    limit_dc_v = 0.5f;
    panel_reset();
    store_abort();
}

void board_task(void)
{
    board_poll();
    list_task();
    temp_task();
    panel_task();
}
