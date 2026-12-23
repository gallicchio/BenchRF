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
#include "watch.h"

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
    synth_guard();
}

void board_init(void)
{
    setup s;
    synth_init();                                   /* first the lines that may hurt: the unpowered synthesizer's */
    hal_pin_out(PIN_TRIG_OUT, false);
    atten_init();
    switches_off();                                 /* the shift registers' lines stay let go until their supply is proved, by the ADCs */
    adc_init();
    setup_default(&s);
    setup_apply_internal(&s);
    if (!switches_fault() && !adc_ok())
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
    setup_off();                                    /* first by the way that cannot fail, then by the chain, if it is well */
    setup_default(&s);
    setup_apply_internal(&s);
    meter_reset();
    limit_dc_v = 0.5f;
    panel_reset();
    store_abort();
}

void board_park(void)
{
    board_reset();
    setup_off();
}

/* Once a second, or the RF side could be without its supply, or with what a gap in it has left, for as long as nobody asks for anything */
static void rail_task(void)
{
    static uint64_t next;
    if (hal_us() < next)
        return;
    next = hal_us() + 1000000;
    if (!switches_fault())
        setup_verify();
}

void board_task(void)
{
    board_poll();
    rail_task();
    watch_task();
    list_task();
    temp_task();
    panel_task();
}
