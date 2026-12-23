#include "atten.h"
#include "board_pins.h"
#include "hal.h"

static int now = ATT_MAX_Q;

static void send(unsigned latch, unsigned word)
{
    for (int i = 0; i < 8; i++) {                   /* least significant bit first; the eighth must be 0 */
        hal_put(PIN_RF_DAT, word >> i & 1);
        hal_tick();
        hal_put(PIN_RF_CLK, true);
        hal_tick();
        hal_put(PIN_RF_CLK, false);
    }
    hal_put(PIN_RF_DAT, false);
    hal_tick();
    hal_put(latch, true);
    hal_tick();
    hal_put(latch, false);
}

static void split(int q, int *a, int *b)
{
    *a = q > ATT_MAX_Q / 2 ? ATT_MAX_Q / 2 : q;
    *b = q - *a;
}

void atten_set(int q)
{
    int a, b;
    split(q, &a, &b);                               /* both move the same way, so between the two latches the link is */
    send(PIN_ATT1_LE, (unsigned)a);                 /* between its old value and its new one */
    send(PIN_ATT2_LE, (unsigned)b);
    now = q;
    hal_delay_us(5);                                /* PE43711: settled to 0.05 dB in 1.6 us */
}

void atten_init(void)
{
    hal_pin_out(PIN_RF_CLK, false);
    hal_pin_out(PIN_RF_DAT, false);
    hal_pin_out(PIN_ATT1_LE, false);
    hal_pin_out(PIN_ATT2_LE, false);
    atten_set(ATT_MAX_Q);
}

int atten_now(void) { return now; }
