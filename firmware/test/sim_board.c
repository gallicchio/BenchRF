/* sim_board.c: what sits at the controller's pins, edge by edge: hal.h for a PC. The parts behave as their data sheets say,
 * and what a data sheet forbids is counted (sim.h, sim_breaches). Time is the PC's, plus every delay the firmware asks for, which
 * takes no time here. */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "board_pins.h"
#include "hal.h"
#include "sim.h"
#include "sim_flash.h"
#include "sim_tables.h"

sim_state S;
void (*sim_due)(uint64_t us);

#ifdef BENCHRF_BARE                 /* firmware/bare/bare.c: this board in the RAM of a real RP2350. Time is the chip's, hal_rp2350.c waits, */
#include "../bare/bare.h"           /* polls and tells it; and the model takes longer than any pulse, so none is too short */
#define STEP_NS 5000000
#else
#define STEP_NS 500000
#endif

static uint64_t skew_ns;            /* time the firmware has waited for */
static bool level[30], output[30];
static int pull[30];

/* ---- time */

#ifdef BENCHRF_BARE
uint64_t sim_ns(void) { return bare_ns(); }
#else
uint64_t sim_ns(void)
{
    static uint64_t start;
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    uint64_t now = (uint64_t)t.tv_sec * 1000000000u + (uint64_t)t.tv_nsec;
    if (!start)
        start = now;
    return now - start + skew_ns;
}
#endif

static bool over;                   /* the meter hears more than S.over_dbm: looked at whenever something changes */

static bool synth_locked_now(void);

static void changed(void)
{
    over = sim_meter_dbm() > S.over_dbm;
    S.breach.unlocked += sim_synth_now().hz > 0 && !synth_locked_now();
}

static void skip_ns(uint64_t ns)
{
    skew_ns += ns;
    if (over) {
        S.over_us += (double)ns / 1000;
        S.over_us_max = fmax(S.over_us_max, S.over_us);
    } else {
        S.over_us = 0;
    }
    if (sim_due)
        sim_due(sim_ns() / 1000);
}

void sim_skip_us(uint64_t us)
{
    for (; us > 100; us -= 100)
        skip_ns(100000);
    skip_ns(us * 1000);
    changed();
}

#ifndef BENCHRF_BARE
uint64_t hal_us(void) { return sim_ns() / 1000; }
void hal_delay_us(uint32_t us) { sim_skip_us(us); }
void hal_tick(void) { skip_ns(HAL_TICK_NS); }
#endif

/* A pin's last edges, in the firmware's own time, against the least a part needs. */
static uint64_t edge_at[30];
static void quick(unsigned pin, unsigned ns)
{
    if (skew_ns - edge_at[pin] < ns)
        S.breach.timing++;
}

/* ---- the chain of 74HC595s and the switches behind it */

static uint8_t reg[N_CHIP], out[N_CHIP];
static bool ref_on[2];              /* the ADCs' references */
static void held(void);

/* PE42482 data sheet, table 6 (LS = 0): V4 V3 V2 V1 to a throw; typed from there and not taken from the firmware's table.
 * V4 = 1 with all others 0 terminates every port; the other codes with V4 = 1 are not defined. */
static int throw_at(int code)
{
    static const int8_t t[16] = {1, 5, 3, 7, 2, 6, 4, 8, 0, -1, -1, -1, -1, -1, -1, -1};
    return t[code];
}

static void switches(void)
{
    bool any = false;
    int undefined = S.breach.undefined;
    int code[N_SW] = {0};
    for (int c = 0; c < N_CHIP; c++)
        for (int q = 0; q < 8; q++) {
            int v = out[c] >> q & 1;
            if (S.out_bit == c * 8 + q)
                v = S.out_level;
            code[sim_chain[c][q][0]] |= v << (sim_chain[c][q][1] - 1);
        }
    for (int s = 0; s < N_SW; s++) {
        int was = S.at[s];
        S.code[s] = S.oe ? code[s] : sim_pulled[s];
        int at = throw_at(S.code[s]);
        if (at < 0) {
            S.breach.undefined++;
            at = 0;
        }
        if (S.stuck[s] >= 0)
            at = S.stuck[s];
        else if (was && at && was != at)
            S.breach.direct++;
        any |= was != at;
        S.at[s] = at;
    }
    S.latches += any;
    S.bad_latches += S.breach.undefined != undefined;
    if (any) {
        S.trig_in += S.trig_at_latch;
        S.trig_at_latch = 0;
    }
    for (int j = 0; j < N_JK && any; j++) {
        int to = sim_meets(j);
        S.met[j] |= to < 0 ? 0 : 1u << to;
    }
    changed();
}

void sim_switches_again(void) { switches(); }

static void stick(void)
{
    if (S.chain_bit >= 0)
        reg[S.chain_bit / 8] = (uint8_t)((reg[S.chain_bit / 8] & ~(1 << S.chain_bit % 8)) | S.chain_level << S.chain_bit % 8);
}

/* The registers drive the switches while their supply is there and OE is low; a pin that is no output leaves OE to its 4.7k, up */
static void enable(void)
{
    S.oe = !S.rf_rail_dead && output[PIN_SR_OE_N] && !level[PIN_SR_OE_N];
    switches();
}

void sim_rf_rail(bool dead)
{
    S.rf_rail_dead = dead;
    ref_on[0] = ref_on[1] = false;
    for (int c = 0; c < N_CHIP; c++)                /* they wake up with anything */
        reg[c] = out[c] = (uint8_t)(0x35 * c + 0x5a);
    enable();
    held();
}

static void chain_clock(void)
{
    if (S.rf_rail_dead)
        return;
    for (int c = N_CHIP - 1; c > 0; c--)
        reg[c] = (uint8_t)(reg[c] << 1 | reg[c - 1] >> 7);
    reg[0] = (uint8_t)(reg[0] << 1 | level[PIN_SR_DAT]);
    stick();
}

/* ---- the attenuators: PE43711, serial */

static uint8_t att_reg;
static void att_latch(int k)
{
    if (S.rf_rail_dead)
        return;
    if (att_reg & 0x80)
        S.breach.synth++;           /* D7 must be 0 */
    S.att[k] = (att_reg & 0x7f) * 0.25;
}

/* ---- the synthesizer: MAX2871 */

static uint64_t power_ns;           /* when its supply was switched, last */
static bool powered;
static uint32_t syn_shift, syn[6];
static int syn_bits, syn_reading;   /* the clocks left of a read-back */
static uint64_t syn_first, syn_start;
static bool syn_twice;

static double rail(void)
{
    double us = (double)(sim_ns() - power_ns) / 1000;
    if (powered)
        return S.rail_dead ? 0 : us < 750 ? 0 : us > 950 ? 3.3 : 3.3 * (us - 750) / 200;    /* TPS7A20: 750 us typical */
    return power_ns ? 3.3 * exp(-us / 1700) : 0;    /* its 150 ohm across about 11 uF */
}

static bool listens[30];            /* its input buffer is on */
static bool while_read[30];         /* and that only while it is read: hal_rp2350.c, for RP2350-E9 */

static void held(void)
{
    S.breach.floating += (listens[PIN_SR_RD] && S.rf_rail_dead) || (listens[PIN_SYN_MUX] && !((syn[2] >> 26 & 7) | (syn[5] >> 18 & 1) << 3));
    static const unsigned in[] = {PIN_SYN_CLK, PIN_SYN_DAT, PIN_SYN_LE, PIN_SYN_CE, PIN_SYN_RFEN};
    static const unsigned rf[] = {PIN_SR_CLK, PIN_SR_DAT, PIN_SR_LATCH, PIN_SR_OE_N, PIN_RF_CLK, PIN_RF_DAT, PIN_ATT1_LE, PIN_ATT2_LE};
    for (unsigned i = 0; i < 8; i++)
        S.breach.backfed += S.rf_rail_dead && ((output[rf[i]] && level[rf[i]]) || (!output[rf[i]] && pull[rf[i]] == PULL_UP));
    if (powered && rail() > 2.8)
        return;
    for (unsigned i = 0; i < 5; i++)
        S.breach.held += output[in[i]] && level[in[i]];
    for (unsigned p = PIN_SYN_LD;; p = PIN_SYN_MUX) {
        S.breach.held += (output[p] && level[p]) || (!output[p] && pull[p] == PULL_UP);
        if (p == PIN_SYN_MUX)
            break;
    }
}

static void synth_latch(void)
{
    uint32_t w = syn_shift, a = w & 7;
    if (rail() < 2.8)
        return;
    if (a == 6) {
        syn_reading = 31;
        return;
    }
    bool bad = syn_bits < 32 || a == 7;
    uint32_t n = w >> 15 & 0xffff, f = w >> 3 & 0xfff;
    if (a == 0)
        bad |= w >> 31 ? n < 16 || f : n < 19 || n > 4091 || f >= (syn[1] >> 3 & 0xfff);
    if (a == 1)
        bad |= w >> 31 || (w >> 3 & 0xfff) < 2 || !(w >> 15 & 0xfff);
    if (a == 2)
        bad |= w >> 31 || (w >> 29 & 3) == 1 || (w >> 14 & 0x3ff) != 1 || (w >> 24 & 3) || (w >> 3 & 7) || !(w >> 6 & 1);
    if (a == 4)
        bad |= w >> 29 != 3 || ((w >> 24 & 3) << 8 | (w >> 12 & 255)) != 500 || (w >> 8 & 1) || !(w >> 23 & 1);
    if (a == 5)
        bad |= w >> 31 || (w >> 26 & 7) || (w >> 19 & 7) || (w >> 7 & 0x7ff);
    S.breach.synth += bad;
    if (a < 6)
        syn[a] = w;
    if (a == 0) {
        syn_start = sim_ns();
        if (!syn_first)
            syn_first = syn_start;
        else if (syn_start - syn_first >= 19900000)
            syn_twice = true;       /* the data sheet: all registers twice, 20 ms apart, before it can be trusted to start */
    }
    changed();
}

static double synth_vco(void)
{
    uint32_t m = syn[1] >> 3 & 0xfff;
    return 25e6 * ((syn[0] >> 15 & 0xffff) + (m ? (double)(syn[0] >> 3 & 0xfff) / m : 0));
}

static bool synth_runs(void)
{
    double v = synth_vco();
    return !S.synth_dead && rail() > 2.8 && level[PIN_SYN_CE] && syn_twice && v >= 3e9 && v <= 6e9;
}

/* MAX2871 data sheet, p. 15 and 16: LD is high for a moment while the chip still picks a VCO, then low, then high once it has settled.
 * MTLD (register 4, bit 10) keeps the output off while LD is low, and with MUTEDEL (register 3, bit 17) for CDIV * M / 25 MHz more */
static double since_start_us(void) { return (double)(sim_ns() - syn_start) / 1000; }
static bool synth_locked_now(void) { return synth_runs() && !S.unlock && since_start_us() > 250; }

static bool lock_pin(void)
{
    if (S.flicker_us > 0 && (long)(since_start_us() / S.flicker_us) & 1)
        return false;
    return (syn[5] >> 22 & 3) == 1 && synth_runs() && !S.unlock && (since_start_us() < 100 || since_start_us() > 250);
}

static bool muted(void)
{
    double delay = syn[3] >> 17 & 1 ? (double)(syn[3] >> 3 & 0xfff) * (syn[1] >> 3 & 0xfff) / 25 : 0;
    return syn[4] >> 10 & 1 && (!lock_pin() || (delay > 0 && since_start_us() < 250 + delay));
}

sim_synth sim_synth_now(void)
{
    sim_synth s = {rail(), 0, -99};
    if (synth_runs() && level[PIN_SYN_RFEN] && syn[4] >> 5 & 1 && !muted()) {
        s.hz = synth_vco() / (1 << (syn[4] >> 20 & 7));
        s.dbm = -4 + 3.0 * (syn[4] >> 3 & 3);
    }
    return s;
}

static void synth_clock(void)
{
    syn_shift = syn_shift << 1 | level[PIN_SYN_DAT];
    syn_bits++;
}

static bool mux_pin(void)
{
    /* register 6: a clock after LE, then bit 31 (its top four are the chip's number, 0111) */
    uint32_t r6 = 0x70000000u | 0x12340u;
    bool on = (syn[2] >> 26 & 7) == 4 && syn[5] >> 18 & 1;
    return !S.number_dead && on && syn_reading > 0 && syn_reading < 31 && r6 >> (syn_reading + 1) & 1;
}

/* ---- pins */

static void edge(unsigned pin)
{
    bool up = level[pin];
    switch (pin) {
    case PIN_SR_CLK:                                /* 74HC595BQ at 2 V, the worst of its columns: 95 ns, and 65 ns of set-up. And behind */
        quick(PIN_SR_CLK, 100);                     /* 330 ohm and 13 inputs an edge takes up to 37 ns: sim/spice/NOTES.md, c */
        if (up) {
            quick(PIN_SR_DAT, 65);
            chain_clock();
        }
        break;
    case PIN_SR_LATCH:
        quick(PIN_SR_LATCH, 95);
        if (up) {
            quick(PIN_SR_CLK, 95);
            if (!S.rf_rail_dead)
                memcpy(out, reg, sizeof out);
            switches();
        }
        break;
    case PIN_SR_OE_N:
        enable();
        break;
    case PIN_RF_CLK:                                /* PE43711: 30 ns high, 30 ns low, 10 ns of set-up */
        quick(PIN_RF_CLK, 30);
        if (up) {
            quick(PIN_RF_DAT, 10);
            att_reg = (uint8_t)(att_reg >> 1 | level[PIN_RF_DAT] << 7);     /* the first bit in ends up lowest */
        }
        break;
    case PIN_ATT1_LE:
    case PIN_ATT2_LE:
        quick(pin, 30);
        if (up) {
            att_latch(pin == PIN_ATT2_LE);
            changed();
        }
        break;
    case PIN_SYN_PWR_EN:
        powered = up;
        power_ns = sim_ns();
        syn_first = syn_start = 0;
        syn_twice = false;
        memset(syn, 0, sizeof syn);
        changed();
        break;
    case PIN_SYN_CLK:                               /* MAX2871: 50 ns a clock, 25 ns of it high */
        quick(PIN_SYN_CLK, 25);
        if (up) {
            quick(PIN_SYN_DAT, 25);
            if (syn_reading)
                syn_reading--;
            else
                synth_clock();
        }
        break;
    case PIN_SYN_LE:
        if (up) {
            quick(PIN_SYN_CLK, 25);
            synth_latch();
        } else {
            syn_bits = 0;
            syn_reading = 0;
        }
        break;
    case PIN_SYN_RFEN:
    case PIN_SYN_CE:
        changed();
        break;
    case PIN_FL_CS_N:
        sim_flash_select(!up);
        break;
    case PIN_TRIG_OUT:
        S.trig_out += up;
        S.trig_in += up && S.trig_loop;
        break;
    }
    edge_at[pin] = skew_ns;
}

void hal_put(unsigned pin, bool up)
{
    if (!output[pin])
        abort();                                    /* a pin that nobody has made an output */
    if (level[pin] == up) {
        held();
        return;
    }
    level[pin] = up;
    edge(pin);
    held();
}

void hal_pin_out(unsigned pin, bool up)
{
    bool was = output[pin];
    output[pin] = true;
    if (!was)
        level[pin] = pin == PIN_SR_OE_N ? true : pin == PIN_FL_CS_N ? true : false;     /* what the board's own resistors made of it */
    hal_put(pin, up);
}

static void let_go(unsigned pin, int p)
{
    output[pin] = false;
    pull[pin] = p;
    if (pin == PIN_SR_OE_N)
        enable();
    held();
}

void hal_pin_in(unsigned pin, int p)
{
    while_read[pin] = p == PULL_DOWN;
    listens[pin] = !while_read[pin];
    let_go(pin, p);
}

void hal_pin_off(unsigned pin)
{
    listens[pin] = while_read[pin] = false;
    let_go(pin, PULL_DOWN);
}

bool hal_get(unsigned pin)
{
    if (!listens[pin] && !while_read[pin])
        return false;
    switch (pin) {
    case PIN_SR_RD:
        quick(PIN_SR_CLK, 100);
        return !S.rf_rail_dead && reg[N_CHIP - 1] >> 7;
    case PIN_SYN_LD:
        return lock_pin();
    case PIN_SYN_MUX:
        return mux_pin();
    case PIN_BTN_PORT:
        return !S.button[0];
    case PIN_BTN_STATE:
        return !S.button[1];
    }
    return level[pin];
}

/* ---- I2C: two ADS7828 and a TMP117 */

#define N_ADC (sizeof sim_adcs / sizeof *sim_adcs)
#define REF_TAU_US 177.0            /* ADS7828: 1240 us to settle to 12 bits with 1 uF: seven of these */

static double tap[N_ADC];           /* the voltage on each input's capacitor */
static double at_jack[N_ADC];       /* and on each jack's, which only the tap's 1.1 M moves when nothing is plugged in */
static uint64_t tap_ns, ref_ns[2];

static double ref_volts(int chip, uint64_t now)
{
    return ref_on[chip] ? 2.5 * (1 - exp(-(double)(now - ref_ns[chip]) / 1000 / REF_TAU_US)) : 0.01;
}

static void taps(void)              /* bring every input's capacitor up to now */
{
    uint64_t now = sim_ns();
    if (now - tap_ns > 200000000)
        tap_ns = now - 200000000;
    while (tap_ns < now) {
        uint64_t dt = now - tap_ns > STEP_NS ? STEP_NS : now - tap_ns;
        tap_ns += dt;
        for (unsigned i = 0; i < N_ADC; i++) {
            const sim_adc *a = &sim_adcs[i];
            double x = 0, g = 1 / (double)a->r_in, r_in = a->r_in, err = 1 + 0.0005 * ((int)(i * 7 % 5) - 2);  /* resistors, up to 0.1 % off */
            bool open = false;
            if (a->kind == 0) {
                if (!isnan(S.tap_off[a->jack]))
                    err = 1 + S.tap_off[a->jack];
                open = isnan(S.dc[a->jack]) || S.pin_off[a->jack];
                x = at_jack[i] = open ? at_jack[i] : S.dc[a->jack];
            } else if (a->kind == 1 || a->kind == 2) {
                sim_synth y = sim_synth_now();
                tap[i] = sim_detector_volts(a->kind == 1 ? sim_meter_dbm() : sim_reflectometer_dbm(), y.hz > 0 ? y.hz : S.rf_hz);
                continue;
            } else {
                x = a->kind == 3 ? rail() : 5.02;
            }
            double i_in = x * g;
            double gs = g + (a->r_ref > 0 ? 1 / (a->r_ref * err) : 0) + (a->r_gnd > 0 ? 1 / (double)a->r_gnd : 0);
            double to = (i_in + (a->r_ref > 0 ? ref_volts(a->addr - I2C_ADC1, tap_ns) / (a->r_ref * err) : 0)) / gs;
            tap[i] += (to - tap[i]) * (1 - exp(-(double)dt * 1e-9 * gs / (a->c_nf * 1e-9)));
            if (open) {
                double gj = 1 / r_in + (a->r_bleed > 0 ? 1 / (double)a->r_bleed : 0);
                at_jack[i] += (tap[i] / r_in / gj - at_jack[i]) * (1 - exp(-(double)dt * 1e-9 * gj / (a->c_jack_nf * 1e-9)));
            }
        }
    }
}

void sim_dc(int jack, double v)
{
    taps();
    S.dc[jack] = v;
}

static uint64_t rose_ns;

void sim_rf_rise(double us1, double us2)
{
    sim_rf_rail(true);
    sim_rf_rail(false);
    rose_ns = sim_ns();
    S.adc_late_us[0] = us1;
    S.adc_late_us[1] = us2;
}

static int convert(int chip, uint8_t cmd)
{
    int ch = (cmd >> 4 & 3) << 1 | (cmd >> 6 & 1);
    uint64_t now = sim_ns();
    static unsigned noise = 1;
    if (!(cmd & 0x80) || !(cmd & 0x04))
        return 0;                                   /* differential, or the converter off */
    taps();
    double v = ref_volts(chip, now);
    if (!ref_on[chip] || now - ref_ns[chip] < 1240000)
        S.breach.reference++;
    noise = noise * 1103515245u + 12345u;
    for (unsigned i = 0; i < N_ADC; i++)
        if (sim_adcs[i].addr == I2C_ADC1 + chip && sim_adcs[i].channel == ch) {
            double code = floor(tap[i] / v * 4096 + (noise >> 16 & 1023) / 1023.0);
            return (int)fmax(0, fmin(4095, code));
        }
    return 0;
}

bool hal_i2c(uint8_t addr, const uint8_t *w, size_t nw, uint8_t *r, size_t nr)
{
    static uint8_t cmd[2];
    skip_ns((nw + nr + (nw && nr ? 2 : 1)) * 22500);    /* nine bits a byte at 400 kHz */
    if (S.dead[addr & 127] || S.rf_rail_dead) {
        if (addr == I2C_ADC1 || addr == I2C_ADC2)
            ref_on[addr - I2C_ADC1] = false;        /* dead: a chip whose own supply pin has let go */
        return false;
    }
    if (addr == I2C_ADC1 || addr == I2C_ADC2) {
        int chip = addr - I2C_ADC1;
        if ((double)(sim_ns() - rose_ns) / 1000 < S.adc_late_us[chip])
            return false;
        if (nw) {
            taps();
            cmd[chip] = w[nw - 1];
            /* Its reference is off at power-up. PD1 = 1 turns it on with the stop or the repeated start that follows, and
             * PD1 = 0 in any later command turns it off again */
            bool on = cmd[chip] & 0x08;
            if (on && !ref_on[chip])
                ref_ns[chip] = sim_ns();
            ref_on[chip] = on;
        }
        if (nr) {
            int code = convert(chip, cmd[chip]);
            r[0] = (uint8_t)(code >> 8);
            if (nr > 1)
                r[1] = (uint8_t)code;
        }
        return true;
    }
    if (addr == I2C_TEMP) {
        int reg_no = nw ? w[0] : 0, v = reg_no == 0 ? (sim_ns() < 1000000000 ? -32768 : (int)lrint(S.temp / 0.0078125))
                                        : reg_no == 0x0f ? 0x0117 : reg_no == 1 ? 0x0220 : 0;
        for (size_t i = 0; i < nr; i++)
            r[i] = (uint8_t)(i ? v : v >> 8);
        return true;
    }
    return false;
}

/* ---- the rest */

void hal_spi(const uint8_t *o, uint8_t *in, size_t n)
{
    skip_ns(n * 400);
    for (size_t i = 0; i < n; i++) {
        uint8_t v = sim_flash_byte(o ? o[i] : 0);
        if (in)
            in[i] = v;
    }
}

void hal_leds(const uint32_t *grb, unsigned n)
{
    for (unsigned i = 0; i < n && i < 64; i++)
        S.led[i] = grb[i];
    S.led_frames++;
}

uint32_t hal_trigger_edges(void) { return (uint32_t)S.trig_in; }

#ifndef BENCHRF_BARE
static uint64_t polled_ns;

void hal_poll(void)
{
    S.poll_gap_us = fmax(S.poll_gap_us, (double)(skew_ns - polled_ns) / 1000);
    polled_ns = skew_ns;
}
#endif

void sim_board_start(void)
{
    memset(&S, 0, sizeof S);
    S.chain_bit = S.out_bit = -1;
    S.rf_hz = 1e9;
    S.temp = 23.5;
    S.over_dbm = 100;
    for (int s = 0; s < N_SW; s++) {
        S.stuck[s] = -1;
        S.at[s] = 0;
        S.code[s] = 8;
        for (int k = 0; k < 9; k++)
            S.std[s][k] = -1;
    }
    sim_rf_model(1.02, 1.08, 0.045);
    sim_rf_lengths(0, 0);
    sim_rf_mismatch(0.07, 0.18, 1);         /* PE42482, 100 MHz to 1 GHz, typical return loss: 23 dB closed, 15 dB terminated */
    for (int j = 0; j < N_JK; j++) {
        S.tap_off[j] = NAN;
        S.dc[j] = NAN;
        S.rf_dbm[j] = -INFINITY;
    }
    for (int c = 0; c < N_CHIP; c++)                /* what shift registers and attenuators wake up with */
        reg[c] = out[c] = (uint8_t)(0x35 * c + 0x5a);
    S.att[0] = S.att[1] = 31.75;
    skew_ns = 1000;
    tap_ns = sim_ns();
}
