/* parts.c: what every part on the board does, pin by pin. The pin numbers, truth tables, registers and times are typed from the data
 * sheets named at each part (docs/DATASHEETS.md), not from gen/lib.py or the firmware. Times are the worst the sheet allows. */
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include "board.h"
#include "rf.h"

#define SHEET(p, what, have, need) do { if ((have) < (need)) finding("timing", "%s: %s of %.0f ns, its data sheet asks for %.0f", (p)->ref, what, (double)(have) / 12, (double)(need) / 12); } while (0)
static part *only(int type, int k) { for (int i = 0; i < n_parts; i++) if (parts[i]->type == type && parts[i]->index == k) return parts[i]; return NULL; }
#define NEW(T) T *s = calloc(1, sizeof(T)); p->s = s
static void needs(part *p, int pin, double lo, double hi, const char *what)    /* a supply pin that must be at a voltage */
{
    if (p->net[pin] < 0) { finding("supply", "%s pin %d (%s) is in no net", p->ref, pin, what); return; }
    double v = pin_volts(p, pin);
    if (v < lo || v > hi) finding("supply", "%s pin %d (%s) is at %.2f V, not %.2f to %.2f", p->ref, pin, what, v, lo, hi);
}

/* ---- U1, the RP2354A in QFN-60: data sheet 1.2.1.1 */
static const u8 gpio_pin[30] = {2, 3, 4, 5, 7, 8, 9, 10, 12, 13, 14, 15, 16, 17, 18, 19, 27, 28, 29, 31, 32, 33, 34, 35, 36, 37, 40, 41, 42, 43};
static u8 pin_gpio[64];
static part *chip;
static const double gpio_ohms[4] = {120, 60, 40, 30};           /* 2, 4, 8, 12 mA: estimates; the sheet only bounds VOL at 0.5 V */
static void chip_pin(part *p, int pin, int level) { (void)p; (void)level; chip_pad_changed(pin_gpio[pin]); }
void board_gpio(int g, int drive, int pull)
{
    static part *pulls[2];
    (void)pulls;
    if (!chip) return;
    int pin = gpio_pin[g];
    double v = 0, r = 0, vio = vcc_of(chip);
    if (drive >= 0) { v = drive ? vio : 0; r = gpio_ohms[pull >> 4 & 3]; }
    else if ((pull & 3) == 1) { v = vio; r = corner_pull; }
    else if ((pull & 3) == 2) { v = 0; r = corner_pull; }
    pin_drive(chip, pin, v, chip->on ? r : 0);
}
extern bool chip_pad_listens(int g);
bool chip_listens(int pin) { return chip_powered && chip_pad_listens(pin_gpio[pin]); }
int board_gpio_level(int g) { return chip && chip->on ? pin_level(chip, gpio_pin[g]) : 0; }
static event core_ev;
static void core_up(void *x)
{
    (void)x;
    static const u8 io[] = {1, 11, 20, 30, 38, 45}, dv[] = {6, 23, 39};
    for (unsigned i = 0; i < sizeof io; i++) needs(chip, io[i], 2.97, 3.63, "IOVDD");
    needs(chip, 44, 2.97, 3.63, "ADC_AVDD"); needs(chip, 46, 2.97, 3.63, "VREG_AVDD"); needs(chip, 49, 2.7, 5.5, "VREG_VIN"); needs(chip, 53, 3.14, 3.63, "USB_OTP_VDD");
    needs(chip, 54, 2.97, 3.63, "QSPI_IOVDD"); needs(chip, 47, -0.1, 0.1, "VREG_PGND"); needs(chip, 61, -0.1, 0.1, "GND");
    stiff_set(chip->net[48], pin_volts(chip, 49) > 2.7 && pin_volts(chip, 46) > 2.7 ? 1.1 : 0);      /* the core's own regulator, through the coil */
    for (unsigned i = 0; i < sizeof dv; i++) needs(chip, dv[i], 1.05, 1.16, "DVDD");
    needs(chip, 50, 1.05, 1.16, "VREG_FB");
    if (pin_volts(chip, 6) > 1.0 && !chip_powered) { chip_powered = true; chip_reset(0); }
}
static void chip_power(part *p, bool on)
{
    (void)p;
    if (on) { for (int g = 0; g < 30; g++) board_gpio(g, -1, 2); event_at(&core_ev, now + US(500), core_up, NULL); }    /* the pads' reset state: pulled down */
    else { chip_powered = false; event_off(&core_ev); stiff_set(chip->net[48], 0); for (int g = 0; g < 30; g++) board_gpio(g, -1, 0); }
}
int board_bootsel(void)             /* QSPI_SS, pin 60: the flash is in the package, the pin is there for the button */
{
    extern double net_goal(int n);
    pin_drive(chip, 60, vcc_of(chip), corner_pull);
    return net_goal(chip->net[60]) > 2.0;
}
bool board_crystal(void)            /* 12 MHz from XOUT through its resistor and back to XIN */
{
    part *x = only(T_XTAL, 0);
    if (!x || !chip) return false;
    double a = pin_ohms(chip, 22);
    extern int net_joined(int a, int b);
    bool ok = x->net[1] == chip->net[21] && net_joined(chip->net[22], x->net[3]);
    bool rev = x->net[3] == chip->net[21] && net_joined(chip->net[22], x->net[1]);
    return (ok || rev) && a < 3000;
}

/* ---- 74HC595BQ, Nexperia Rev. 12: the -40 to 85 C columns at 2 V, which 3.3 V is sure to keep */
typedef struct { u8 reg, out; u64 ck, ds, st, ck_up; event q7, qn; int q7s; } hc595;
int plant_shift = -1, plant_shift_level, plant_out = -1, plant_out_level;
static const u8 hc_q[8] = {15, 1, 2, 3, 4, 5, 6, 7};
static void hc_outputs(part *p)
{
    hc595 *s = p->s;
    bool en = p->on && pin_level(p, 13) == 0;
    for (int i = 0; i < 8; i++) {
        int v = s->out >> i & 1;
        if (plant_out == p->index * 8 + i) v = plant_out_level;
        pin_drive(p, hc_q[i], v ? vcc_of(p) : 0, en ? 60 : 0);
    }
}
static void hc_q7(void *x) { part *p = x; hc595 *s = p->s; pin_drive(p, 9, s->q7s ? vcc_of(p) : 0, p->on ? 60 : 0); }
static void hc_qn(void *x) { hc_outputs(x); }
static void hc_stick(part *p, hc595 *s) { if (plant_shift >= 0 && plant_shift / 8 == p->index) s->reg = (u8)((s->reg & ~(1 << plant_shift % 8)) | plant_shift_level << plant_shift % 8); }
static void hc_pin(part *p, int pin, int level)
{
    hc595 *s = p->s;
    if (!p->on) return;
    if (pin == 14) { if (s->ck_up && now - s->ck_up < NS(3)) finding("timing", "%s: DS changes %.1f ns after SHCP rose, its data sheet asks for 3 of hold", p->ref, (double)(now - s->ck_up) / 12); s->ds = now; }
    else if (pin == 11) {
        SHEET(p, "an SHCP pulse", now - s->ck, NS(95));
        s->ck = now;
        if (!level) return;
        SHEET(p, "DS to SHCP set-up", now - s->ds, NS(65));
        s->ck_up = now;
        if (pin_level(p, 10) != 1) { s->reg = 0; return; }
        s->reg = (u8)(s->reg << 1 | (pin_level(p, 14) == 1));
        hc_stick(p, s);
        if (s->q7s != s->reg >> 7) { s->q7s = s->reg >> 7; event_at(&s->q7, now + NS(200), hc_q7, p); }
    } else if (pin == 12) {
        SHEET(p, "an STCP pulse", now - s->st, NS(95));
        s->st = now;
        if (!level) return;
        SHEET(p, "SHCP to STCP set-up", now - s->ck_up, NS(95));
        s->out = s->reg;
        event_at(&s->qn, now + NS(55), hc_qn, p);       /* STCP to Qn: typical at 2 V */
    } else if (pin == 13) event_at(&s->qn, now + NS(47), hc_qn, p);
    else if (pin == 10 && !level) { s->reg = 0; s->q7s = 0; hc_q7(p); }
}
void hc_again(void) { for (int k = 0; k < 13; k++) { part *p = only(T_HC595, k); if (p) hc_outputs(p); } }
static void hc_power(part *p, bool on)
{
    hc595 *s = p->s;
    if (on) { s->reg = (u8)(0x35 * p->index + 0x5a); s->out = (u8)~s->reg; s->q7s = s->reg >> 7; s->ck = s->ds = s->st = 0; }   /* it wakes up with anything */
    hc_outputs(p);
    hc_q7(p);
}

/* ---- PE42482, DOC-81227-4: table 5 */
typedef struct { int at, code, bad; u64 bad_from; event ev, bad_ev; } sw_t;
u64 sw_brief;                       /* the longest time at a code that is not defined which passed by itself */
static void sw_bad(void *x)
{
    part *p = x;
    sw_t *s = p->s;
    finding("switch", "%s: V4 to V1 = 1%d%d%d, which its data sheet does not define", p->ref, s->bad >> 2, s->bad >> 1 & 1, s->bad & 1);
    breach.undefined++;
    s->bad_from = 0;
}
int plant_stuck[26];
long sw_latches;
int sw_at(int k) { part *p = only(T_SWITCH, k); return p ? ((sw_t *)p->s)->at : 0; }
int sw_code(int k) { part *p = only(T_SWITCH, k); return p ? ((sw_t *)p->s)->code : 0; }
static void sw_look(void *x)
{
    part *p = x;
    sw_t *s = p->s;
    static const signed char t0[8] = {1, 5, 3, 7, 2, 6, 4, 8};                 /* LS = 0: V3 V2 V1 */
    int v = (pin_level(p, 9) == 1) | (pin_level(p, 10) == 1) << 1 | (pin_level(p, 11) == 1) << 2, v4 = pin_level(p, 12) == 1, ls = pin_level(p, 1) != 0, was = s->at;
    s->code = v | v4 << 3;
    if (!p->on) s->at = 0;
    else if (v4) s->at = 0;                         /* 1000: all terminated; any other with V4 is not defined, and taken for the same */
    if (p->on && v4 && v) { s->bad = v; if (!s->bad_from) { s->bad_from = now; event_at(&s->bad_ev, now + US(1), sw_bad, p); } }
    else if (s->bad_from) { event_off(&s->bad_ev); if (now - s->bad_from > sw_brief) sw_brief = now - s->bad_from; s->bad_from = 0; }
    if (!p->on || v4) ;
    else s->at = t0[ls ? 7 - v : v];
    if (plant_stuck[p->index] >= 0) s->at = plant_stuck[p->index];
    static u64 last;
    if (s->at == was) return;
    if (was && s->at && p->on && plant_stuck[p->index] < 0) breach.direct++;
    if (now - last > US(1)) sw_latches++;           /* one edge of the latch, however many switches move */
    last = now;
    rf_changed();
}
static void sw_pin(part *p, int pin, int level) { (void)pin; (void)level; sw_t *s = p->s; event_at(&s->ev, now + NS(20), sw_look, p); }
static void sw_power(part *p, bool on) { (void)on; sw_look(p); }
void sw_again(void) { for (int k = 0; k < 26; k++) { part *p = only(T_SWITCH, k); if (p) sw_look(p); } }

/* ---- an I2C slave: bit by bit, and its times in fast mode */
typedef struct i2c i2c;
struct i2c {
    int sda, scl;                   /* pins */
    int addr;
    int state, bit, ack;            /* state: 0 idle, 1 address, 2 to us, 3 from us */
    u8 sh, out;
    bool dead, mine, reading, was_stop;
    u64 sda_at, scl_up, scl_down, stop_at, start_at;
    void (*start)(part *, bool reading);
    bool (*byte)(part *, u8);
    u8 (*next)(part *);
    void (*end)(part *, bool restart);
    const char *who;
};
bool plant_i2c_dead[128];
static void i2c_sda(part *p, i2c *s, int low) { pin_drive(p, s->sda, 0, low && p->on ? 60 : 0); }
static void i2c_pin(part *p, i2c *s, int pin, int level)
{
    if (!p->on) return;
    if (pin == s->sda) {
        bool high = pin_level(p, s->scl) == 1;
        s->sda_at = now;
        if (!high) return;
        if (!level) {                                                   /* START */
            if (s->state == 0 && s->stop_at) SHEET(p, "I2C bus free time", now - s->stop_at, NS(1300));
            else if (s->state) SHEET(p, "I2C repeated start set-up", now - s->scl_up, NS(600));
            if (s->mine && s->end) s->end(p, true);
            s->state = 1; s->bit = 0; s->sh = 0; s->mine = false;
            s->start_at = now;
        } else if (s->state != 0 || s->mine) {                          /* STOP */
            SHEET(p, "I2C stop set-up", now - s->scl_up, NS(600));
            if (s->mine && s->end) s->end(p, false);
            s->state = 0; s->mine = false; s->stop_at = now;
            i2c_sda(p, s, 0);
        }
        return;
    }
    if (level) {
        if (s->scl_down) SHEET(p, "I2C SCL low", now - s->scl_down, NS(1300));
        s->scl_up = now;
        if (s->state == 0) return;
        if (now - s->sda_at < NS(100)) SHEET(p, "I2C data set-up", now - s->sda_at, NS(100));
        int v = pin_level(p, s->sda) == 1;
        if (s->bit < 8) { if (s->state != 3) s->sh = (u8)(s->sh << 1 | v); s->bit++; }
        else { s->ack = v; s->bit = 9; }
        return;
    }
    if (s->start_at) { SHEET(p, "I2C start hold", now - s->start_at, NS(600)); s->start_at = 0; }
    else if (s->scl_up) SHEET(p, "I2C SCL high", now - s->scl_up, NS(600));
    s->scl_down = now;
    if (s->state == 0) return;
    if (s->bit == 8) {                                                  /* the acknowledge comes */
        if (s->state == 1) {
            s->mine = s->sh >> 1 == s->addr && !plant_i2c_dead[s->addr & 127];
            if (!s->mine) { s->state = 0; return; }
            s->reading = s->sh & 1;
            if (s->start) s->start(p, s->reading);
            i2c_sda(p, s, 1);
        } else if (s->state == 2) i2c_sda(p, s, s->byte(p, s->sh));
        else i2c_sda(p, s, 0);
        return;
    }
    if (s->bit == 9) {
        s->bit = 0;
        if (s->state == 1) s->state = s->reading ? 3 : 2;
        else if (s->state == 3 && s->ack) { s->state = 0; i2c_sda(p, s, 0); return; }
        s->sh = 0;
        if (s->state == 3) s->out = s->next(p);
    }
    if (s->state == 3) i2c_sda(p, s, !(s->out >> (7 - s->bit) & 1)); else i2c_sda(p, s, 0);
}

/* ---- ADS7828, SBAS181C */
typedef struct { i2c bus; u8 cmd; bool ref; u64 ref_from; int code, half; } ads;
static void ads_start(part *p, bool reading)
{
    ads *s = p->s;
    if (!reading) return;
    int ch = (s->cmd >> 4 & 3) << 1 | (s->cmd >> 6 & 1);
    double ref = pin_volts(p, 10), v = pin_volts(p, 1 + ch) - pin_volts(p, 11);
    s->half = 0;
    if (!(s->cmd & 0x80)) finding("adc", "%s: a differential conversion", p->ref);
    if (!(s->cmd & 4)) { finding("adc", "%s converts with PD0 = 0: its converter powers down after each", p->ref); }
    if (!s->ref || now - s->ref_from < US(1240)) { breach.reference++; finding("adc", "%s converts %.0f us after its reference went on; it needs 1240", p->ref, s->ref ? (double)(now - s->ref_from) / 12000 : -1.0); }
    if (v < -0.2 || v > vcc_of(p) + 0.2) finding("adc", "%s CH%d is at %.2f V", p->ref, ch, v);
    double r = pin_ohms(p, 1 + ch);
    if (r > 20e3) finding("adc", "%s CH%d: its source has %.0f k; 1 uA of leakage is an error of %.0f mV", p->ref, ch, r / 1e3, r * 1e-3);
    static unsigned noise = 1;
    noise = noise * 1103515245u + 12345u;
    double code = floor(v / (ref > 0.05 ? ref : 0.05) * 4096 + (noise >> 16 & 1023) / 1023.0);
    s->code = (int)fmax(0, fmin(4095, code));
}
static bool ads_byte(part *p, u8 v)
{
    ads *s = p->s;
    s->cmd = v;
    bool on = v & 8;
    if (on && !s->ref) s->ref_from = now;
    s->ref = on;
    pin_drive(p, 10, 2.5, on ? 110 : 0);
    if (!on) pin_drive(p, 10, 0, 1e6);
    return true;
}
static u8 ads_next(part *p) { ads *s = p->s; return (u8)(s->half++ & 1 ? s->code : s->code >> 8); }
static void ads_pin(part *p, int pin, int level) { ads *s = p->s; if (pin == 12 || pin == 13) s->bus.addr = 0x48 | (pin_level(p, 12) == 1) | (pin_level(p, 13) == 1) << 1; else i2c_pin(p, &s->bus, pin, level); }
static void ads_power(part *p, bool on) { ads *s = p->s; s->bus.state = 0; s->bus.mine = false; s->ref = false; s->cmd = 0; if (!on) { pin_drive(p, 10, 0, 0); pin_drive(p, 15, 0, 0); } else pin_drive(p, 10, 0, 1e6); }

/* ---- TMP117, SNOSD82C, WSON-6 */
typedef struct { i2c bus; int reg, half; u64 from; } tmp;
double board_temp = 23.5;
static void tmp_start(part *p, bool reading) { tmp *s = p->s; s->half = 0; if (!reading) s->bus.was_stop = true; }
static bool tmp_byte(part *p, u8 v) { tmp *s = p->s; if (s->bus.was_stop) { s->reg = v & 15; s->bus.was_stop = false; } return true; }
static u8 tmp_next(part *p)
{
    tmp *s = p->s;
    int v = s->reg == 0 ? (now - s->from < MS(1000) ? -32768 : (int)lrint(board_temp / 0.0078125)) : s->reg == 15 ? 0x0117 : s->reg == 1 ? 0x0220 : s->reg == 2 ? 0x6000 : s->reg == 3 ? 0x8000 : 0;
    return (u8)(s->half++ & 1 ? v : v >> 8);
}
static void tmp_pin(part *p, int pin, int level) { tmp *s = p->s; if (pin != 4) i2c_pin(p, &s->bus, pin, level); }
static void tmp_power(part *p, bool on) { tmp *s = p->s; s->from = now; s->reg = 0; s->bus.state = 0; if (!on) pin_drive(p, 6, 0, 0); }
static void tmp_address(part *p)    /* ADD0 to GND, V+, SDA, SCL */
{
    tmp *s = p->s;
    s->bus.addr = p->net[4] == p->net[2] ? 0x48 : p->net[4] == p->net[5] ? 0x49 : p->net[4] == p->net[6] ? 0x4a : p->net[4] == p->net[1] ? 0x4b : -1;
    if (s->bus.addr < 0) finding("i2c", "%s: ADD0 is on none of GND, V+, SDA, SCL", p->ref);
}

/* ---- W25Q128JV, Rev. L */
typedef struct { u8 *mem; u8 sh, cmd, sr1; int bit, n; u32 at; bool sel, wel, asleep, reset_armed; u64 busy, ck, ck_up, di, cs, first; int out; u8 page[256]; int page_n; int do_v; event ev; } w25;
int plant_flash_dead;
long flash_ops;
int plant_flash_die = -1;
double flash_erase_ms = 45, flash_page_us = 400;    /* typical; the most is 400 and 3000 */
u8 *board_flash(void) { part *p = only(T_FLASH, 0); return p ? ((w25 *)p->s)->mem : NULL; }
extern void board_power_off(void);
static bool w_busy(w25 *s) { return now < s->busy; }
static void w_do(void *x) { part *p = x; w25 *s = p->s; pin_drive(p, 2, s->do_v ? vcc_of(p) : 0, s->sel && s->do_v >= 0 && p->on && !plant_flash_dead ? 60 : 0); }
static void w_out(part *p, w25 *s, int v) { s->do_v = v; event_at(&s->ev, now + NS(7), w_do, p); }      /* tCLQV: 6 or 7 ns */
static u32 w_erase_size(u8 c) { return c == 0x20 ? 4096 : c == 0x52 ? 32768 : c == 0xd8 ? 65536 : 0; }
static u8 w_next(w25 *s)
{
    switch (s->cmd) {
    case 0x05: return (u8)(s->sr1 | w_busy(s) | s->wel << 1);
    case 0x35: return 0x02; case 0x15: return 0x60;
    case 0x9f: { static const u8 id[3] = {0xef, 0x40, 0x18}; return id[(s->n - 1) % 3]; }
    case 0x90: return s->n >= 4 ? (s->n & 1 ? 0x17 : 0xef) : 0;
    case 0x4b: return s->n >= 5 ? (u8)(0xd1 + s->n * 29) : 0;
    case 0xab: return s->n >= 4 ? 0x17 : 0;
    case 0x03: case 0x0b: if (s->n >= (s->cmd == 3 ? 4 : 5)) return s->mem[s->at++ & 0xffffff];
    }
    return 0;
}
static bool w_answers(w25 *s) { return s->cmd == 5 || s->cmd == 0x35 || s->cmd == 0x15 || s->cmd == 0x9f || (s->cmd == 0x90 && s->n >= 4) || (s->cmd == 0x4b && s->n >= 5) || (s->cmd == 0xab && s->n >= 4) || (s->cmd == 3 && s->n >= 4) || (s->cmd == 0x0b && s->n >= 5); }
static void w_byte(part *p, w25 *s, u8 v)
{
    if (s->n == 0) {
        s->cmd = v;
        s->page_n = 0;
        if (w_busy(s) && v != 5 && v != 0x35 && v != 0x15) { finding("flash", "%s is sent %02x while it is busy", p->ref, v); s->cmd = 0; }
        if (s->asleep && v != 0xab) s->cmd = 0;
    } else if (s->n <= 3) s->at = s->at << 8 | v;
    else if (s->cmd == 2) { s->page[s->page_n++ & 255] = v; }
    s->n++;
}
static void w_end(part *p, w25 *s)
{
    if (s->bit % 8) finding("flash", "%s is deselected in the middle of a byte", p->ref);
    u32 at = s->at & 0xffffff, size = w_erase_size(s->cmd);
    bool dies = false;
    if ((s->cmd == 2 && s->n > 4) || (size && s->n == 4) || (s->cmd == 0xc7 && s->n == 1)) {
        if (!s->wel) { finding("flash", "%s: %02x without write enable", p->ref, s->cmd); return; }
        flash_ops++;
        if (plant_flash_die > 0 && --plant_flash_die == 0) { dies = true; plant_flash_die = -1; }
    }
    if (s->cmd == 6) s->wel = true;
    else if (s->cmd == 4) s->wel = false;
    else if (s->cmd == 2 && s->n > 4) {
        int n = s->page_n > 256 ? 256 : s->page_n;
        if ((at & 255) + (u32)n > 256) finding("flash", "%s: a page program runs over the page's end and wraps", p->ref);
        for (int i = 0; i < (dies ? n / 2 : n); i++) { u32 a = (at & ~255u) | ((at + (u32)i) & 255); if (s->page[i] & ~s->mem[a]) finding("flash", "%s: a program over bytes that are not erased", p->ref); s->mem[a] &= s->page[i]; }
        s->busy = now + (u64)(flash_page_us * 12000); s->wel = false;
    } else if (size && s->n == 4) {
        if (dies) for (u32 i = 0; i < size; i += 3) s->mem[(at & ~(size - 1)) + i] = 0xff; else memset(s->mem + (at & ~(size - 1)), 0xff, size);
        s->busy = now + (u64)(flash_erase_ms * (size == 4096 ? 1 : size == 32768 ? 2.7 : 3.3) * 12e6); s->wel = false;
    } else if (s->cmd == 0xc7 || s->cmd == 0x60) { memset(s->mem, 0xff, 1 << 24); s->busy = now + MS(40000); s->wel = false; }
    else if (s->cmd == 0xb9) s->asleep = true;
    else if (s->cmd == 0xab) s->asleep = false;
    else if (s->cmd == 0x66) { s->reset_armed = true; return; }
    else if (s->cmd == 0x99 && s->reset_armed) { s->wel = false; if (w_busy(s)) finding("flash", "%s is reset while it writes", p->ref); s->busy = now + US(30); s->asleep = false; }
    s->reset_armed = false;
    if (dies) board_power_off();
}
static void w_pin(part *p, int pin, int level)
{
    w25 *s = p->s;
    if (!p->on) return;
    if (pin == 1) {
        if (!level) {
            SHEET(p, "/CS high", now - s->cs, NS(50));
            if (now < s->first) finding("timing", "%s is selected before its supply has been good for 20 us", p->ref);
            s->sel = true; s->bit = 0; s->n = 0; s->at = 0; s->cmd = 0;
        } else if (s->sel) { SHEET(p, "/CS hold after CLK", now - s->ck_up, NS(3)); w_end(p, s); s->sel = false; w_out(p, s, -1); }
        s->cs = now;
        return;
    }
    if (pin == 5) { if (s->sel && now - s->ck_up < NS(2)) SHEET(p, "DI hold", now - s->ck_up, NS(2)); s->di = now; return; }
    if (pin != 6) { if (s->sel) finding("flash", "%s pin %d moves", p->ref, pin); return; }
    if (!s->sel) return;
    if (level) {
        SHEET(p, "/CS to CLK", now - s->cs, NS(3));
        SHEET(p, "DI set-up", now - s->di, NS(1));
        SHEET(p, "a CLK period", now - s->ck_up, NS(20));               /* 50 MHz for 03h */
        s->ck_up = now;
        s->sh = (u8)(s->sh << 1 | (pin_level(p, 5) == 1));
        if (++s->bit % 8 == 0) w_byte(p, s, s->sh);
    } else if (w_answers(s) || (s->bit % 8 == 0 && s->n)) {
        if (s->bit % 8 == 0) { if (w_answers(s)) s->out = w_next(s); else { s->out = -1; } }
        if (s->out >= 0 && w_answers(s)) { int v = s->out >> (7 - s->bit % 8) & 1; if (v != s->do_v) w_out(p, s, v); }
    }
    s->ck = now;
}
static void w_power(part *p, bool on) { w25 *s = p->s; s->sel = false; s->wel = false; s->asleep = false; s->busy = 0; s->do_v = -1; s->first = now + US(20); if (!on) pin_drive(p, 2, 0, 0); }

/* ---- PE43711, DOC-68814: serial, LSB first */
typedef struct { u8 reg; double db; u64 ck, ck_up, si, le; } att_t;
double att_db(int k) { part *p = only(T_ATT, k); return p ? ((att_t *)p->s)->db : 0; }
static void att_pin(part *p, int pin, int level)
{
    att_t *s = p->s;
    if (!p->on) return;
    if (pin == 18) { if (s->ck_up && now - s->ck_up < NS(10)) SHEET(p, "SI hold", now - s->ck_up, NS(10)); s->si = now; }
    else if (pin == 17) {
        SHEET(p, "a CLK pulse", now - s->ck, NS(30));
        s->ck = now;
        if (!level) return;
        SHEET(p, "SI set-up", now - s->si, NS(10));
        s->ck_up = now;
        s->reg = (u8)(s->reg >> 1 | (pin_level(p, 18) == 1) << 7);
        if (pin_level(p, 16) == 1) finding("timing", "%s is clocked while LE is high", p->ref);
    } else if (pin == 16) {
        SHEET(p, "an LE pulse", now - s->le, NS(30));
        s->le = now;
        if (!level) return;
        SHEET(p, "LE set-up", now - s->ck_up, NS(10));
        if (pin_level(p, 3) != 1) { finding("attenuator", "%s: P/S is low: it takes its parallel pins, which are all low", p->ref); s->db = 0; rf_changed(); return; }
        if (s->reg & 0x80) { finding("attenuator", "%s: D7 is 1", p->ref); breach.synth++; }
        s->db = (s->reg & 127) * 0.25;
        rf_changed();
    } else if (pin == 3 && !level) finding("attenuator", "%s: P/S is low: it takes its parallel pins", p->ref);
}
static void att_power(part *p, bool on)
{
    static const u8 d[7] = {24, 23, 22, 21, 20, 19, 1};                 /* D6 .. D1 on 19 to 24, D0 on 1: what it starts with */
    att_t *s = p->s;
    int v = 0;
    for (int i = 0; i < 7; i++) { double x = pin_volts(p, d[i]); if (x > 1.17) v |= i == 6 ? 1 : 2 << i; }
    s->db = on ? v * 0.25 : 0; s->reg = 0x5a;
    rf_changed();
}

/* ---- MAX2871, 19-7106 Rev. 4 */
typedef struct { u32 sh, r[6]; int bits, reading; u64 ck, ck_up, da, le, start, first; bool twice, seen_high; event ld; } synth_t;
int plant_synth_dead, plant_unlock, plant_number_dead;       /* the last: its MUX pin gives nothing back, and all else works */
double plant_level, plant_flicker;
static part *synth;
static double vco(synth_t *s) { u32 m = s->r[1] >> 3 & 0xfff; return 25e6 * ((s->r[0] >> 15 & 0xffff) + (m ? (double)(s->r[0] >> 3 & 0xfff) / m : 0)); }
extern bool osc_runs(part *p, int pin);
static bool syn_runs(part *p)
{
    synth_t *s = p->s;
    double v = vco(s);
    return p->on && !plant_synth_dead && pin_level(p, 4) == 1 && s->twice && v >= 3e9 && v <= 6e9 && osc_runs(p, 29);
}
double synth_hz(void) { if (!synth) return 0; synth_t *s = synth->s; return syn_runs(synth) && pin_level(synth, 26) == 1 && s->r[4] >> 5 & 1 ? vco(s) / (1 << (s->r[4] >> 20 & 7)) : 0; }
double synth_dbm(void) { synth_t *s = synth->s; return -4 + 3.0 * (s->r[4] >> 3 & 3); }
double synth_rail(void) { return synth ? vcc_of(synth) : 0; }
static void syn_ld(void *x)
{
    part *p = x;
    synth_t *s = p->s;
    double us = (double)(now - s->start) / 12000;
    /* it goes up and down while the chip still looks for its VCO: the trap in the data sheet */
    bool v = (s->r[5] >> 22 & 3) == 1 && syn_runs(p) && (us < 100 || us > 250) && !plant_unlock;
    if (plant_flicker > 0 && syn_runs(p)) { v = v && (u64)(us / plant_flicker) & 1; event_at(&s->ld, now + (u64)(plant_flicker * 12000), syn_ld, p); }
    else if (us < 260) event_at(&s->ld, now + US(us < 100 ? 101 - (int)us : 251 - (int)us > 0 ? 251 - (int)us : 1), syn_ld, p);
    pin_drive(p, 25, v ? vcc_of(p) : 0, p->on ? 100 : 0);
}
void synth_again(void) { if (synth) { syn_ld(synth); rf_changed(); } }
static void syn_mux(part *p)
{
    synth_t *s = p->s;
    u32 r6 = 0x70000000u | 0x12340u;
    bool on = (s->r[2] >> 26 & 7) == 4 && s->r[5] >> 18 & 1;
    bool v = on && !plant_number_dead && s->reading > 0 && s->reading < 31 && r6 >> (s->reading + 1) & 1;
    pin_drive(p, 30, v ? vcc_of(p) : 0, p->on && (s->r[2] >> 26 & 7) ? 100 : 0);
}
static void syn_latch(part *p)
{
    synth_t *s = p->s;
    u32 w = s->sh, a = w & 7;
    if (a == 6) { s->reading = 31; return; }
    bool bad = s->bits < 32 || a == 7;
    u32 n = w >> 15 & 0xffff, f = w >> 3 & 0xfff;
    if (a == 0) bad |= w >> 31 ? n < 16 || f : n < 19 || n > 4091 || f >= (s->r[1] >> 3 & 0xfff);
    if (a == 1) bad |= w >> 31 || (w >> 3 & 0xfff) < 2 || !(w >> 15 & 0xfff);
    if (a == 2) bad |= w >> 31 || (w >> 29 & 3) == 1 || (w >> 14 & 0x3ff) != 1 || (w >> 24 & 3) || (w >> 3 & 7) || !(w >> 6 & 1);
    if (a == 4) bad |= w >> 29 != 3 || ((w >> 24 & 3) << 8 | (w >> 12 & 255)) != 500 || (w >> 8 & 1) || !(w >> 23 & 1);
    if (a == 5) bad |= w >> 31 || (w >> 26 & 7) || (w >> 19 & 7) || (w >> 7 & 0x7ff);
    if (bad) { finding("synthesizer", "%s: register %u is given %08x after %d clocks: its data sheet forbids that", p->ref, a, w, s->bits); breach.synth++; }
    if (a < 6) s->r[a] = w;
    if (a == 0) {
        static const u8 v[] = {6, 10, 16, 17, 28, 32};
        for (int i = 0; i < 6; i++) needs(p, v[i], 3.0, 3.6, "a supply");
        s->start = now;
        if (!s->first) s->first = now; else if (now - s->first >= US(19900)) s->twice = true;
        syn_ld(p);
    }
    syn_mux(p);
    rf_changed();
}
static void syn_pin(part *p, int pin, int level)
{
    synth_t *s = p->s;
    if (!p->on) return;
    if (pin == 2) { if (s->ck_up && now - s->ck_up < NS(25)) SHEET(p, "DATA hold", now - s->ck_up, NS(25)); s->da = now; }
    else if (pin == 1) {
        SHEET(p, "a CLK pulse", now - s->ck, NS(25));
        s->ck = now;
        if (!level) return;
        SHEET(p, "DATA set-up", now - s->da, NS(25));
        SHEET(p, "a CLK period", now - s->ck_up, NS(50));
        s->ck_up = now;
        if (s->reading) { s->reading--; syn_mux(p); } else { s->sh = s->sh << 1 | (pin_level(p, 2) == 1); s->bits++; }
    } else if (pin == 3) {
        SHEET(p, "an LE pulse", now - s->le, NS(20));
        s->le = now;
        if (level) { SHEET(p, "CLK to LE", now - s->ck_up, NS(20)); syn_latch(p); } else { s->bits = 0; s->reading = 0; syn_mux(p); }
    } else { syn_ld(p); rf_changed(); }
}
static void syn_power(part *p, bool on)
{
    synth_t *s = p->s;
    memset(s->r, 0, sizeof s->r);
    s->first = s->start = 0; s->twice = false; s->reading = s->bits = 0;
    if (!on) { event_off(&s->ld); pin_drive(p, 25, 0, 0); pin_drive(p, 30, 0, 0); }
    rf_changed();
}

/* ---- AD8317, Rev. D: measurement mode wants VSET on VOUT */
static void det_tick(part *p)
{
    bool ref = p->index == 1;       /* which of the two hears the meter follows from the net: rf.c */
    if (p->net[4] != p->net[5]) finding("detector", "%s: VSET is not on VOUT", p->ref);
    pin_drive(p, 5, p->on ? rf_detector(p, ref) : 0, p->on ? 10 : 0);
}

/* ---- WS2812B-2020 */
typedef struct { u64 up, down, period; u32 bits; int n; u32 rgb; bool out; event ev, latch; } led_t;
long led_frames;
u32 led_seen[64];
u64 led_bit_min = NEVER, led_low_min = NEVER, led_high_min[2] = {NEVER, NEVER}, led_high_max[2];
static void led_do(void *x) { part *p = x; led_t *s = p->s; pin_drive(p, 1, s->out ? vcc_of(p) : 0, p->on ? 100 : 0); }
static void led_latch(void *x) { part *p = x; led_t *s = p->s; if (s->n >= 24) { led_seen[p->index] = s->rgb; if (p->index == 0) led_frames++; } else if (s->n) finding("LED", "%s: a frame of %d bits", p->ref, s->n); s->n = 0; }
static void led_pin(part *p, int pin, int level)
{
    led_t *s = p->s;
    (void)pin;
    if (!p->on) return;
    if (level) {
        if (p->index == 0 && s->up && s->n) {
            u64 b = now - s->up, lo = now - s->down;
            if (b < led_bit_min) led_bit_min = b;
            if (lo < led_low_min) led_low_min = lo;
            if (lo < NS(580)) SHEET(p, "a low", lo, NS(580));
        }
        s->up = now;
        event_off(&s->latch);
    } else {
        u64 h = now - s->up;
        int one = h > NS(450);
        if (p->index == 0) {
            if (h < led_high_min[one]) led_high_min[one] = h;
            if (h > led_high_max[one]) led_high_max[one] = h;
            if (h < NS(220) || (h > NS(380) && h < NS(580)) || h > NS(1000)) finding("timing", "%s: a high of %.0f ns is neither a 0 (220 to 380) nor a 1 (580 to 1000)", p->ref, (double)h / 12);
        }
        if (s->n < 24) s->rgb = s->rgb << 1 | (u32)one;
        s->n++;
        s->down = now;
        event_at(&s->latch, now + US(280), led_latch, p);
    }
    if (s->n > 24 || (s->n == 24 && level)) { s->out = level; event_at(&s->ev, now + NS(150), led_do, p); }     /* the 25th bit on goes to the next */
}
static void led_power(part *p, bool on) { led_t *s = p->s; s->n = 0; s->out = false; led_do(p); (void)on; }

/* ---- SN74LVC2G17, SCES381 */
static void buf_pin(part *p, int pin, int level) { pin_drive(p, pin == 1 ? 6 : 4, level ? vcc_of(p) : 0, p->on ? 20 : 0); }
static void buf_power(part *p, bool on) { (void)on; buf_pin(p, 1, pin_level(p, 1)); buf_pin(p, 3, pin_level(p, 3)); }

/* ---- TPS7A2033, SBVS338: 750 us from EN to regulation, 150 ohm of discharge */
typedef struct { int state; u64 from; double v; event ev; double tau_us; } ldo_t;
int plant_ldo_dead = -1;            /* index of a regulator that gives nothing */
double ldo_delay_us = 750, ldo_rise_us = 200;
static void ldo_step(void *x)
{
    part *p = x;
    ldo_t *s = p->s;
    double in = pin_volts(p, 1), us = (double)(now - s->from) / 12000;
    if (s->state == 1) {
        double v = us < ldo_delay_us ? 0 : 3.3 * fmin(1, (us - ldo_delay_us) / ldo_rise_us);
        v = fmin(v, fmax(0, in - 0.15));
        if (plant_ldo_dead == p->index) v = 0;
        s->v = fmax(v, s->v > 0.05 && us < ldo_delay_us ? s->v : 0);
        stiff_set(p->net[5], v);
        if (us < ldo_delay_us + ldo_rise_us) event_at(&s->ev, now + US(us < ldo_delay_us - 50 ? 50 : 10), ldo_step, p);
        else if (v < 3.2 && plant_ldo_dead != p->index) finding("supply", "%s: %.2f V in is not enough for 3.3 V out", p->ref, in);
    } else {
        s->v *= exp(-50 / s->tau_us);
        if (s->v < 0.02) s->v = 0;
        stiff_set(p->net[5], s->v);
        if (s->v > 0) event_at(&s->ev, now + US(50), ldo_step, p);
    }
}
static void ldo_look(part *p)
{
    ldo_t *s = p->s;
    double in = pin_volts(p, 1), en = pin_volts(p, 3);
    int want = in > 1.6 && en > (s->state ? 0.3 : 0.9);
    if (want == s->state) return;
    s->state = want;
    s->from = now;
    s->v = pin_volts(p, 5);
    ldo_step(p);
}
static void ldo_pin(part *p, int pin, int level) { (void)pin; (void)level; ldo_look(p); }
void ldo_again(int k) { part *p = only(T_LDO, k); if (p && ((ldo_t *)p->s)->state) { ldo_t *s = p->s; s->state = 0; ldo_look(p); } }

/* ---- TLV9004: four CMOS amplifiers, rail to rail. SBOS833, TSSOP-14 */
double amp_offset_mv = 0.4;         /* the typical size of it; every section has its own sign */
static void amp_tick(part *p)
{
    static const u8 out[4] = {1, 7, 8, 14}, neg[4] = {2, 6, 9, 13}, pos[4] = {3, 5, 10, 12};
    double vp = vcc_of(p), vm = pin_volts(p, 11);
    for (int i = 0; i < 4; i++) {
        if (p->net[out[i]] < 0) continue;
        double a = pin_volts(p, pos[i]), o;
        if (p->net[neg[i]] == p->net[out[i]]) o = a + ((i ^ p->index) & 1 ? -1e-3 : 1e-3) * amp_offset_mv;
        else { o = a > pin_volts(p, neg[i]) ? vp : vm; finding("amplifier", "%s: section %d has no feedback", p->ref, i + 1); }
        pin_drive(p, out[i], fmax(vm + 0.01, fmin(vp - 0.01, o)), p->on ? 5 : 0);
    }
}

/* ---- diodes, oscillator, buttons, jacks, USB-C */
long trig_out;
static void jack_pin(part *p, int pin, int level) { (void)p; (void)pin; trig_out += level; }
static double diode_drop(part *p) { return p->index == 0 ? 0.35 : 0.85; }       /* B5819W at some 0.3 A, M7 at 20 to 200 mA: from their curves, roughly */
static void diode_tick(part *p)     /* 1: cathode, 2: anode */
{
    double a = pin_volts(p, 2), v = fmax(0, a - diode_drop(p));
    stiff_set(p->net[1], v);
}
bool osc_runs(part *who, int pin)   /* the pin gets the 25 MHz oscillator's output, through what is in series */
{
    part *o = only(T_OSC, 0);
    extern int net_coupled(int a, int b, int hops);
    return o && pin_volts(o, 4) > 2.9 && pin_volts(o, 1) > 2.3 && fabs(pin_volts(o, 2)) < 0.1 && net_coupled(who->net[pin], o->net[3], 3);
}
static event bounce[4];
static int bounces[4], pressed[4];
static void button_ev(void *x)
{
    part *p = x;
    int k = p->index & 3;
    int closed = pressed[k] ^ (bounces[k] & 1);
    pin_drive(p, 1, pin_volts(p, 2), closed ? 1 : 0);
    if (bounces[k]-- > 0) event_at(&bounce[k], now + US(180 + 97 * bounces[k]), button_ev, p);
}
void emu_button(int k, int down, int bouncing) { part *p = only(T_BUTTON, k); if (!p) return; pressed[k & 3] = down; bounces[k & 3] = bouncing; button_ev(p); }
void emu_jack(int k, double volts, double ohms) { part *p = only(T_JACK, k); if (p) pin_drive(p, 1, volts, ohms); }
double emu_jack_volts(int k) { part *p = only(T_JACK, k); return p ? pin_volts(p, 1) : 0; }

/* USB-C receptacle. 1-4: VBUS (A4 A9 B4 B9), 5 6: CC (A5 B5), 7 8: D+ (A6 B6), 9 10: D- (A7 B7) */
static part *usbc;
static int cable, flipped;          /* 0: none, 1: plugged in */
static void host_vbus(void *x) { (void)x; for (int i = 1; i <= 4; i++) stiff_set(usbc->net[i], cable ? 5.0 : 0); parts_tick(); }
static event vbus_ev;
void emu_plug(int on, int flip)
{
    if (!usbc) return;
    cable = on; flipped = flip;
    int cc = 5 + flip;
    pin_drive(usbc, 5, 5, on && !flip ? 56e3 : 0);
    pin_drive(usbc, 6, 5, on && flip ? 56e3 : 0);
    if (on) {                       /* a type C source gives VBUS only when it finds 5.1 k on the CC it is wired to */
        extern double net_goal(int n);
        double v = net_goal(usbc->net[cc]);
        if (v < 0.25 || v > 0.61) { finding("USB", "%s: a USB-C source reads %.2f V on CC (it wants 0.25 to 0.61) and gives no VBUS", usbc->ref, v); cable = 0; return; }
    }
    pin_drive(usbc, 7 + flip, 0, on ? 15e3 : 0);
    pin_drive(usbc, 9 + flip, 0, on ? 15e3 : 0);
    if (!on) { pin_drive(usbc, 7 + !flip, 0, 0); pin_drive(usbc, 9 + !flip, 0, 0); }
    if (on) event_at(&vbus_ev, now + MS(1), host_vbus, NULL); else host_vbus(NULL);
    extern void usb_replug(void);
    if (!on) usb_replug();
}
static bool line_ok(void)           /* one J and one K from the chip's driver to the plug: 45 ohm less the resistors, at the levels of USB 2.0 7.1.2 */
{
    bool ok = true;
    for (int k = 0; k < 2; k++) {
        pin_drive(chip, 52, k ? 3.3 : 0, 20); pin_drive(chip, 51, k ? 0 : 3.3, 20);
        double p = pin_volts(usbc, 7 + flipped), m = pin_volts(usbc, 9 + flipped);
        (void)p; (void)m;
        extern double net_goal(int n);
        p = net_goal(usbc->net[7 + flipped]); m = net_goal(usbc->net[9 + flipped]);
        if (k ? p < 2.8 || m > 0.3 : m < 2.8 || p > 0.3) ok = false;
    }
    pin_drive(chip, 51, 0, 0);
    pin_drive(chip, 52, 0, 0);
    return ok;
}
int board_usb_attach(bool pull_up)
{
    extern double net_goal(int n);
    if (!chip || !usbc || !cable) return 0;
    static bool checked;
    pin_drive(chip, 52, 3.3, pull_up && chip->on ? 1500 : 0);
    if (!pull_up) return 0;
    double p = net_goal(usbc->net[7 + flipped]), m = net_goal(usbc->net[9 + flipped]);
    if (m > 2.0) { finding("USB", "the host sees the pull-up on D-: a low-speed device. D+ and D- are swapped"); return -1; }
    if (p < 2.0) { finding("USB", "the host sees no pull-up: D+ is at %.2f V", p); return -1; }
    if (!checked) {
        checked = true;
        bool ok = line_ok();
        pin_drive(chip, 52, 3.3, 1500);
        if (!ok) { finding("USB", "the data lines do not get through to the plug"); return -1; }
    }
    return 1;
}
void board_power_off(void) { emu_plug(0, flipped); }

/* ---- */
void parts_tick(void)
{
    for (int i = 0; i < n_parts; i++) {
        part *p = parts[i];
        switch (p->type) {
        case T_DIODE: diode_tick(p); break;
        case T_LDO: ldo_look(p); break;
        case T_OPAMP: amp_tick(p); break;
        case T_DET: det_tick(p); break;
        }
    }
    rf_tick();
}
void parts_make(part *p)
{
    switch (p->type) {
    case T_CHIP:
        chip = p; p->vcc = 1; p->vmin = 2.5; p->power = chip_power;
        for (int g = 0; g < 30; g++) { pin_gpio[gpio_pin[g]] = (u8)g; pin_listen(p, gpio_pin[g], 0.8 / 3.3, 2.0, chip_pin); }
        break;
    case T_HC595: { NEW(hc595); (void)s; p->vcc = 16; p->vmin = 2.0; p->power = hc_power; for (int k = 10; k <= 14; k++) pin_listen(p, k, 0.3, 0.7, hc_pin); break; }
    case T_SWITCH: { NEW(sw_t); (void)s; plant_stuck[p->index] = -1; p->vcc = 8; p->vmin = 2.3; p->power = sw_power; pin_listen(p, 1, 0.6 / 3.3, 1.17, sw_pin); for (int k = 9; k <= 12; k++) pin_listen(p, k, 0.6 / 3.3, 1.17, sw_pin); break; }
    case T_ADC: {
        NEW(ads); p->vcc = 16; p->vmin = 2.7; p->power = ads_power;
        s->bus = (i2c){.sda = 15, .scl = 14, .addr = 0x48, .start = ads_start, .byte = ads_byte, .next = ads_next};
        for (int k = 12; k <= 15; k++) pin_listen(p, k, 0.3, 0.7, ads_pin);
        break; }
    case T_TEMP: {
        NEW(tmp); p->vcc = 5; p->vmin = 1.7; p->power = tmp_power;
        s->bus = (i2c){.sda = 6, .scl = 1, .start = tmp_start, .byte = tmp_byte, .next = tmp_next};
        tmp_address(p);
        pin_listen(p, 1, 0.3, 0.7, tmp_pin); pin_listen(p, 6, 0.3, 0.7, tmp_pin);
        break; }
    case T_FLASH: { NEW(w25); s->mem = malloc(1 << 24); memset(s->mem, 0xff, 1 << 24); p->vcc = 8; p->vmin = 2.7; p->power = w_power; static const u8 in[] = {1, 3, 5, 6, 7}; for (int k = 0; k < 5; k++) pin_listen(p, in[k], 0.3, 0.7, w_pin); break; }
    case T_SYNTH: { NEW(synth_t); (void)s; synth = p; p->vcc = 10; p->vmin = 2.8; p->power = syn_power; static const u8 in[] = {1, 2, 3, 4, 26}; for (int k = 0; k < 5; k++) pin_listen(p, in[k], 0.4 / 3.3, 1.5, syn_pin); break; }
    case T_ATT: { NEW(att_t); (void)s; p->vcc = 2; p->vmin = 2.3; p->power = att_power; static const u8 in[] = {3, 16, 17, 18}; for (int k = 0; k < 4; k++) pin_listen(p, in[k], 0.6 / 3.3, 1.17, att_pin); break; }
    case T_DET: p->vcc = 7; p->vmin = 3.0; break;
    case T_LED: { NEW(led_t); (void)s; p->vcc = 4; p->vmin = 3.3; p->power = led_power; pin_listen(p, 3, 0.7 / 3.3, 0.55, led_pin); break; }
    case T_BUFFER: p->vcc = 5; p->vmin = 1.65; p->power = buf_power; pin_listen(p, 1, 0.8 / 3.3, 2.0, buf_pin); pin_listen(p, 3, 0.8 / 3.3, 2.0, buf_pin); break;
    case T_LDO: { NEW(ldo_t); s->tau_us = 1700; pin_listen(p, 3, 0.3 / 3.3, 0.9 / 3.3, ldo_pin); break; }
    case T_OPAMP: p->vcc = 4; p->vmin = 1.8; break;
    case T_USBC: usbc = p; break;
    case T_JACK: if (p->index == 23) pin_listen(p, 1, 0.8 / 3.3, 2.0, jack_pin); break;
    }
}
u32 emu_switches(int *at, int *code) { for (int k = 0; k < 26; k++) { at[k] = sw_at(k); code[k] = sw_code(k); } return (u32)sw_latches; }
int emu_oe(void) { part *p = only(T_HC595, 0); return p && p->on && pin_level(p, 13) == 0; }
double emu_led_ns(int k) { u64 v = k == 0 ? led_bit_min : k == 1 ? led_low_min : k < 4 ? led_high_min[k - 2] : led_high_max[k - 4]; return (double)v / 12; }
const char *emu_part_ref(int type, int k) { part *p = only(type, k); return p ? p->ref : ""; }
