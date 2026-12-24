#include "switches.h"
#include <string.h>
#include "adc.h"
#include "board_pins.h"
#include "errors.h"
#include "hal.h"

static uint8_t now[N_SWITCH];
static bool fault = true;           /* until the chain has been read back once */

const uint8_t *switches_now(void) { return now; }
bool switches_fault(void) { return fault; }

/* One pass of a pattern through the chain. What comes out at the far end is what was in it: compared with old, unless
 * old is NULL. The first bit in ends up in the last chip's Q7. (Which chip is broken cannot be told: everything that is read
 * has passed through all that follow.) */
static bool shift(const uint8_t in[N_CHAIN], const uint8_t *old)
{
    bool same = true;
    for (int chip = N_CHAIN - 1; chip >= 0; chip--)
        for (int q = 7; q >= 0; q--) {
            hal_put(PIN_SR_DAT, in[chip] >> q & 1);
            hal_tick();
            if (old && hal_get(PIN_SR_RD) != (old[chip] >> q & 1))
                same = false;
            hal_put(PIN_SR_CLK, true);
            hal_tick();
            hal_put(PIN_SR_CLK, false);
        }
    hal_tick();
    hal_put(PIN_SR_DAT, false);                     /* no line rests high: it would feed the registers' supply if that failed */
    return same;
}

static void pattern(const uint8_t set[N_SWITCH], uint8_t out[N_CHAIN])
{
    for (int c = 0; c < N_CHAIN; c++)
        out[c] = (uint8_t)(switch_code[set[chain_switch[c][0]]] | switch_code[set[chain_switch[c][1]]] << 4);
}

/* Shift, check, latch, check. If it fails, *lose tells whether the switches have it, or anything else that is not what they had: then all has to go off. */
static bool send(const uint8_t set[N_SWITCH], bool *lose)
{
    uint8_t p[N_CHAIN], old[N_CHAIN];
    bool same = false, ours = true;
    pattern(set, p);
    pattern(now, old);
    *lose = false;
    for (int go = 0; go < 2 && !same; go++) {       /* a second try, for a glitch: a broken line fails again */
        bool was = shift(p, go || fault ? NULL : old);
        ours = ours && was;
        same = shift(p, p);
    }
    if (!same)
        return false;
    /* The chain is sound, and what came out of it first was not what had been put in: the supply has been away. The switches are anywhere, and the DC that was
     * read just now was read without a reference. This pass has wiped out the only trace of it */
    if (!ours) {
        *lose = true;
        return false;
    }
    hal_tick();
    hal_put(PIN_SR_LATCH, true);
    hal_tick();
    hal_put(PIN_SR_LATCH, false);
    *lose = true;
    return shift(p, p);                             /* what was latched was the second pass: this reads that one back */
}

void switches_off(void)
{
    /* OE is let go, not driven: its 4.7k goes to the registers' own supply, which it so cannot feed, and holds it high (against the pin's pull-down of 36k
     * or more) from the first moment that this supply comes back. Low, it would give the switches whatever the registers wake up with */
    hal_pin_off(PIN_SR_OE_N);
    hal_pin_out(PIN_SR_CLK, false);
    hal_pin_out(PIN_SR_DAT, false);
    hal_pin_out(PIN_SR_LATCH, false);
    memset(now, 0, sizeof now);
    fault = true;
}

static bool lost(void)
{
    switches_off();
    rf_rail_doubt();
    return err(E_HARDWARE, "the shift registers do not read back: all ports terminated");
}

/* Their supply before every use of the lines: a register without it must not be fed through its inputs */
static bool no_rail(void)
{
    switches_off();
    return err(E_HARDWARE, "nothing answers on the RF side's 3.3 V: all ports terminated");
}

static bool unchanged(void)
{
    return err(E_HARDWARE, "the shift registers do not read back: nothing was changed");
}

bool switches_init(void)
{
    static const uint8_t off[N_SWITCH];
    bool lose;
    switches_off();
    if (!rf_rail())
        return no_rail();
    hal_pin_out(PIN_SR_OE_N, true);
    hal_pin_in(PIN_SR_RD, PULL_DOWN);            /* nothing drives it while 3V3_RF is missing */
    if (!send(off, &lose))
        return lost();
    memset(now, 0, sizeof now);
    fault = false;
    hal_put(PIN_SR_OE_N, false);
    return true;
}

bool switches_set(const uint8_t want[N_SWITCH])
{
    uint8_t mid[N_SWITCH];
    bool lose, moved = false;
    if (!fault && !rf_rail())
        return no_rail();
    if (fault && !switches_init())
        return false;
    if (!memcmp(want, now, sizeof now))
        return true;
    for (int s = 0; s < N_SWITCH; s++)
        mid[s] = want[s] == now[s] ? now[s] : 0;
    if (memcmp(mid, now, sizeof now)) {
        if (!send(mid, &lose))
            return lose ? lost() : unchanged();
        moved = true;
        memcpy(now, mid, sizeof now);
        hal_delay_us(SWITCH_SETTLE_US);
    }
    if (memcmp(want, now, sizeof now)) {
        if (!send(want, &lose))                     /* half way there is no way back that could be trusted: all off */
            return lose || moved ? lost() : unchanged();
        memcpy(now, want, sizeof now);
        hal_delay_us(SWITCH_SETTLE_US);
    }
    return true;
}

bool switches_verify(void)
{
    uint8_t p[N_CHAIN];
    if (!rf_rail())
        return no_rail();
    if (fault)
        return lost();
    pattern(now, p);
    /* Once and not twice: the first pass puts back what should be there, and a second one would only see that. A supply that was gone for a moment leaves
     * anything in the registers, and has given it to the switches */
    return shift(p, p) || lost();
}

/* What is in the shift registers reaches the switches only with a latch pulse, so any pattern may pass. A bit that is stuck at
 * the level the present setting has there shows with the other level only. */
bool switches_test(void)
{
    uint8_t a[N_CHAIN], b[N_CHAIN], p[N_CHAIN];
    if (fault || !rf_rail())
        return false;
    for (int c = 0; c < N_CHAIN; c++) {
        a[c] = c & 1 ? 0x33 : 0x55;
        b[c] = (uint8_t)~a[c];
    }
    pattern(now, p);
    shift(a, NULL);
    bool ok = shift(b, a);
    ok = shift(p, b) && ok;
    return shift(p, p) && ok;                           /* and the present setting stands in the registers again */
}
