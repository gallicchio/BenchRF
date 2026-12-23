#include "switches.h"
#include <string.h>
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
    return same;
}

static void pattern(const uint8_t set[N_SWITCH], uint8_t out[N_CHAIN])
{
    for (int c = 0; c < N_CHAIN; c++)
        out[c] = (uint8_t)(switch_code[set[chain_switch[c][0]]] | switch_code[set[chain_switch[c][1]]] << 4);
}

/* Shift, check, latch, check. If it fails, *latched tells whether the switches have it. */
static bool send(const uint8_t set[N_SWITCH], bool *latched)
{
    uint8_t p[N_CHAIN];
    bool same = false;
    pattern(set, p);
    *latched = false;
    for (int go = 0; go < 2 && !same; go++) {       /* a second try, for a glitch: a broken line fails again */
        shift(p, NULL);
        same = shift(p, p);
    }
    if (!same)
        return false;
    hal_tick();
    hal_put(PIN_SR_LATCH, true);
    hal_tick();
    hal_put(PIN_SR_LATCH, false);
    *latched = true;
    return shift(p, p);                             /* what was latched was the second pass: this reads that one back */
}

static bool lost(void)
{
    hal_put(PIN_SR_OE_N, true);                     /* every switch to its pull resistors: terminated */
    memset(now, 0, sizeof now);
    fault = true;
    return err(E_HARDWARE, "the shift registers do not read back: all ports terminated");
}

static bool unchanged(void)
{
    return err(E_HARDWARE, "the shift registers do not read back: nothing was changed");
}

bool switches_init(void)
{
    static const uint8_t off[N_SWITCH];
    bool latched;
    hal_pin_out(PIN_SR_OE_N, true);
    hal_pin_out(PIN_SR_CLK, false);
    hal_pin_out(PIN_SR_DAT, false);
    hal_pin_out(PIN_SR_LATCH, false);
    hal_pin_in(PIN_SR_RD, PULL_NONE);
    if (!send(off, &latched))
        return lost();
    memset(now, 0, sizeof now);
    fault = false;
    hal_put(PIN_SR_OE_N, false);
    return true;
}

bool switches_set(const uint8_t want[N_SWITCH])
{
    uint8_t mid[N_SWITCH];
    bool latched, moved = false;
    if (fault && !switches_init())
        return false;
    if (!memcmp(want, now, sizeof now))
        return true;
    for (int s = 0; s < N_SWITCH; s++)
        mid[s] = want[s] == now[s] ? now[s] : 0;
    if (memcmp(mid, now, sizeof now)) {
        if (!send(mid, &latched))
            return latched ? lost() : unchanged();
        moved = true;
        memcpy(now, mid, sizeof now);
        hal_delay_us(SWITCH_SETTLE_US);
    }
    if (memcmp(want, now, sizeof now)) {
        if (!send(want, &latched))                  /* half way there is no way back that could be trusted: all off */
            return latched || moved ? lost() : unchanged();
        memcpy(now, want, sizeof now);
        hal_delay_us(SWITCH_SETTLE_US);
    }
    return true;
}

bool switches_verify(void)
{
    uint8_t p[N_CHAIN];
    if (fault)
        return lost();
    pattern(now, p);
    return shift(p, p) || shift(p, p) || lost();
}

/* What is in the shift registers reaches the switches only with a latch pulse, so any pattern may pass. A bit that is stuck at
 * the level the present setting has there shows with the other level only. */
bool switches_test(void)
{
    uint8_t a[N_CHAIN], b[N_CHAIN], p[N_CHAIN];
    if (fault)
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
