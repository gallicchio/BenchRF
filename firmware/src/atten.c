#include "atten.h"
#include "adc.h"
#include "board_pins.h"
#include "hal.h"

static int now = ATT_MAX_Q;
static bool sent;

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

/* The first takes up to 31 dB, then the second its 31.75, then the first the rest: so neither ever goes back while the sum goes up, and whole dB up to
 * 62 are whole dB in both. Above 5 GHz the data sheet (p. 4) has an error for whole steps only, above 4 GHz none for quarters */
static void split(int q, int *a, int *b)
{
    *b = q < 31 * 4 ? 0 : q - 31 * 4 > ATT_MAX_Q / 2 ? ATT_MAX_Q / 2 : q - 31 * 4;
    *a = q - *b;
}

void atten_set(int q)
{
    int a, b;
    now = q;
    sent = rf_rail();
    if (!sent)
        return;
    split(q, &a, &b);                               /* both move the same way, so between the two latches the link is */
    send(PIN_ATT1_LE, (unsigned)a);                 /* between its old value and its new one */
    send(PIN_ATT2_LE, (unsigned)b);
    hal_delay_us(5);                                /* PE43711: settled to 0.05 dB in 1.6 us */
}

void atten_init(void)
{
    hal_pin_out(PIN_RF_CLK, false);
    hal_pin_out(PIN_RF_DAT, false);
    hal_pin_out(PIN_ATT1_LE, false);
    hal_pin_out(PIN_ATT2_LE, false);
    now = ATT_MAX_Q;
    sent = false;
}

int atten_now(void) { return now; }
bool atten_sent(void) { return sent; }
