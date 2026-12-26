/* chip.c: the RP2354A around the processor: address map, resets, clocks, timers, watchdog, pads, SIO, SPI, I2C, PIO. From the RP2350
 * data sheet and the register descriptions in the Pico SDK. What is not modelled is stored, given back, and listed (chip_unmodelled). */
#include <stdlib.h>
#include <string.h>
#include "emu.h"

u64 now;
u8 *rom, *sram, *flash;
bool chip_powered;
static u32 bootram[0x400];          /* 1 KB of boot RAM and its few registers */

/* ---- registers that are only stored */
#define N_BLOCK 0x80
static u32 *store[2][N_BLOCK];      /* APB, AHB: 0x8000 bytes a block */
static u32 *cell(u32 a)
{
    int k = a >> 28 == 5;
    u32 b = a >> 15 & (N_BLOCK - 1);
    if (!store[k][b]) store[k][b] = calloc(0x1000 / 4, 4);
    return &store[k][b][(a & 0xfff) >> 2];
}
static struct { u32 a, n; char rw; } odd[256];
static int n_odd;
static void note(u32 a, char rw)
{
    for (int i = 0; i < n_odd; i++) if (odd[i].a == a && odd[i].rw == rw) { odd[i].n++; return; }
    if (n_odd < 256) { odd[n_odd].a = a; odd[n_odd].rw = rw; odd[n_odd++].n = 1; }
}
int chip_unmodelled(int i, u32 *a, u32 *n) { if (i >= n_odd) return 0; *a = odd[i].a; *n = odd[i].n; return odd[i].rw; }

/* ---- resets */
enum { RST_I2C0 = 4, RST_IO = 6, RST_PADS = 9, RST_PIO0 = 11, RST_PLL_SYS = 14, RST_PLL_USB = 15, RST_SPI0 = 18, RST_TIMER0 = 23, RST_TIMER1 = 24, RST_USB = 28 };
static u32 resets;
static bool in_reset(int b) { return resets >> b & 1; }
static void block_reset(int b);

/* ---- clocks: every one as ticks a cycle, 0 when it stands still */
#define ROSC_TICKS 1091u            /* 11 MHz: the data sheet's nominal frequency after a reset */
static u32 clk_ref_ctrl, clk_sys_ctrl, clk_peri_ctrl, clk_div[8], xosc_on;
static u64 xosc_ready;
static struct { u32 cs, pwr, fb, prim; u64 lock; } pll[2];
static u32 t_ref, t_sys, t_peri, t_usb;
extern bool board_crystal(void);

static bool xosc_stable(void) { return xosc_on && now >= xosc_ready; }
static u32 pll_ticks(int k)
{
    u32 ref = pll[k].cs & 63, fb = pll[k].fb & 0xfff, d = (pll[k].prim >> 16 & 7) * (pll[k].prim >> 12 & 7);
    if (in_reset(RST_PLL_SYS + k) || !ref || !fb || !d || (pll[k].pwr & 0x21) || now < pll[k].lock || !xosc_stable()) return 0;
    double mhz = 12.0 / ref * fb;
    if (mhz < 750 || mhz > 1600) finding("chip", "PLL %d: its VCO is set to %.0f MHz, outside 750 to 1600", k, mhz);
    if (pll[k].pwr & 8) return 1000 * ref / fb;         /* the post dividers are off: bypassed by nothing but themselves */
    return (u32)(1000ull * ref * d / fb);
}
static void clocks(void)
{
    u32 x = xosc_stable() ? 1000 : 0;
    u32 src = clk_ref_ctrl & 3;
    t_ref = src == 0 ? ROSC_TICKS : src == 2 ? x : src == 3 ? 366210 : pll_ticks(1);
    if (clk_div[0]) t_ref *= clk_div[0] >> 16 ? clk_div[0] >> 16 : 1;
    u32 aux = clk_sys_ctrl >> 5 & 7;
    t_sys = !(clk_sys_ctrl & 1) ? t_ref : aux == 0 ? pll_ticks(0) : aux == 1 ? pll_ticks(1) : aux == 2 ? ROSC_TICKS : aux == 3 ? x : 0;
    if (!t_sys) { stop("clk_sys has no clock"); t_sys = 1000; }
    if (t_sys < 80) finding("chip", "clk_sys runs at %.1f MHz, above the 150 MHz of the data sheet", 12000.0 / t_sys);
    cpu_tick = t_sys;
    aux = clk_peri_ctrl >> 5 & 7;
    t_peri = !(clk_peri_ctrl >> 11 & 1) ? 0 : aux == 0 ? t_sys : aux == 1 ? pll_ticks(0) : aux == 2 ? pll_ticks(1) : aux == 3 ? ROSC_TICKS : aux == 4 ? x : 0;
    t_usb = *cell(0x40010060) >> 11 & 1 ? pll_ticks((*cell(0x40010060) >> 5 & 7) == 0 ? 1 : 0) : 0;
}
bool chip_usb_clock(void) { return t_usb == 250; }
u32 chip_hz(int which) { u32 t = which == 0 ? t_sys : which == 1 ? t_ref : which == 2 ? t_peri : t_usb; return t ? (u32)(TICKS / t) : 0; }

/* ---- ticks and timers */
static u32 tick_ctrl[6], tick_cycles[6];
typedef struct { u64 base, from; bool runs; u32 alarm[4], armed, intr, inte, intf, latch_h, wh; event ev[4]; } timer;
static timer tm[2];
static u64 tick_len(int k) { return tick_ctrl[k] & 1 ? (u64)(tick_cycles[k] ? tick_cycles[k] : 1) * t_ref : 0; }
static u64 timer_now(int k) { u64 l = tick_len(2 + k); return tm[k].runs && l ? tm[k].base + (now - tm[k].from) / l : tm[k].base; }
static void timer_irq(int k) { for (int i = 0; i < 4; i++) cpu_irq(4 * k + i, ((tm[k].intr & tm[k].inte) | tm[k].intf) >> i & 1); }
static void timer_due(void *arg)
{
    int i = (int)(intptr_t)arg, k = i >> 2;
    i &= 3;
    tm[k].armed &= ~(1u << i);
    tm[k].intr |= 1u << i;
    timer_irq(k);
}
static void timer_arm(int k, int i)
{
    u64 l = tick_len(2 + k), t = timer_now(k);
    if (!(tm[k].armed >> i & 1) || !l || !tm[k].runs) { event_off(&tm[k].ev[i]); return; }
    u32 left = tm[k].alarm[i] - (u32)t;
    event_at(&tm[k].ev[i], now + (left ? left : 0x100000000ull) * l - (now - tm[k].from) % l, timer_due, (void *)(intptr_t)(4 * k + i));
}
static void timer_rebase(int k)     /* its tick changes: keep the count */
{
    tm[k].base = timer_now(k);
    tm[k].from = now;
    tm[k].runs = !in_reset(RST_TIMER0 + k);
}
static u32 timer_read(int k, u32 r)
{
    timer *t = &tm[k];
    switch (r) {
    case 0x08: return t->latch_h;
    case 0x0c: { u64 v = timer_now(k); t->latch_h = (u32)(v >> 32); return (u32)v; }
    case 0x10: case 0x14: case 0x18: case 0x1c: return t->alarm[(r - 0x10) / 4];
    case 0x20: return t->armed;
    case 0x24: return (u32)(timer_now(k) >> 32);
    case 0x28: return (u32)timer_now(k);
    case 0x3c: return t->intr;
    case 0x40: return t->inte;
    case 0x44: return t->intf;
    case 0x48: return (t->intr & t->inte) | t->intf;
    }
    return *cell(0x400b0000u + 0x8000u * (u32)k + r);
}
static void timer_write(int k, u32 r, u32 v)
{
    timer *t = &tm[k];
    switch (r) {
    case 0x00: t->wh = v; return;
    case 0x04: t->base = (u64)t->wh << 32 | v; t->from = now; return;
    case 0x10: case 0x14: case 0x18: case 0x1c: t->alarm[(r - 0x10) / 4] = v; t->armed |= 1u << (r - 0x10) / 4; timer_arm(k, (int)(r - 0x10) / 4); return;
    case 0x20: t->armed &= ~v; for (int i = 0; i < 4; i++) timer_arm(k, i); return;
    case 0x3c: t->intr &= ~v; timer_irq(k); return;
    case 0x40: t->inte = v & 15; timer_irq(k); return;
    case 0x44: t->intf = v & 15; timer_irq(k); return;
    }
    *cell(0x400b0000u + 0x8000u * (u32)k + r) = v;
}

/* ---- watchdog */
static struct { u32 ctrl, reason, scratch[8]; u64 ends; event ev; } wd;
u64 chip_fed, chip_fed_gap;         /* for the tests: the longest time between two feeds */
static u32 psm_wdsel;
static void wd_due(void *x) { (void)x; chip_reset(1); wd.reason = 1; }
static u32 wd_left(void) { u64 l = tick_len(4); return !(wd.ctrl >> 30 & 1) || !l ? wd.ctrl & 0xffffff : wd.ends > now ? (u32)((wd.ends - now) / l) : 0; }
static void wd_set(u32 us)
{
    u64 l = tick_len(4);
    wd.ctrl = (wd.ctrl & ~0xffffffu) | (us & 0xffffff);
    if (!(wd.ctrl >> 30 & 1)) { event_off(&wd.ev); return; }
    if (!l) { finding("chip", "the watchdog is on without its tick"); return; }
    wd.ends = now + us * l;
    event_at(&wd.ev, wd.ends, wd_due, NULL);
}

/* ---- pads and the function select */
static u32 pad[30], io_ctrl[30], pad_latch[30], intr[4], inte[4], intf[4];
bool chip_pad_listens(int g) { return pad[g] >> 6 & 1; }
static bool pin_in[30], level_was[30];
static struct { u8 out, oe; } per[30][12];      /* what each function wants of a pin */
u32 sio_out, sio_oe;
u32 chip_pin_writes[4];             /* by the program, since the emulator started: to pin functions and their interrupts, pads, output levels, output enables. The bare build */
u32 chip_rom_pin_writes[4], chip_driven;            /* makes none. The boot ROM's own; and every pin that has ever had its output on */
static void pin_write(int k) { (cpu.r[15] < 0x8000 ? chip_rom_pin_writes : chip_pin_writes)[k]++; }
enum { F_SPI = 1, F_I2C = 3, F_SIO = 5, F_PIO0 = 6 };

static void io_irq(void)
{
    bool on = false;
    for (int i = 0; i < 4; i++) on |= ((intr[i] & inte[i]) | intf[i]) != 0;
    cpu_irq(21, on && !in_reset(RST_IO));
}
static void pad_drive(int p)
{
    u32 f = io_ctrl[p] & 31, pd = pad[p];
    int out = 0, oe = 0;
    if (f == F_SIO) { out = sio_out >> p & 1; oe = sio_oe >> p & 1; }
    else if (f < 12) { out = per[p][f].out; oe = per[p][f].oe; }
    u32 oo = io_ctrl[p] >> 12 & 3, eo = io_ctrl[p] >> 14 & 3;
    out = oo == 1 ? !out : oo == 2 ? 0 : oo == 3 ? 1 : out;
    oe = eo == 1 ? !oe : eo == 2 ? 0 : eo == 3 ? 1 : oe;
    if (pd >> 7 & 1) oe = 0;
    u32 want = (u32)(oe ? 1 + out : 0) | (pd >> 3 & 1) << 2 | (pd >> 2 & 1) << 3 | (pd & 0x30);
    if (pd >> 8 & 1) want = pad_latch[p];       /* isolated: the pad keeps what it had */
    else pad_latch[p] = want;
    if (want & 3) chip_driven |= 1u << p;
    board_gpio(p, (want & 3) == 0 ? -1 : (int)(want & 3) - 1, (int)(want >> 2 & 3) | (int)(want & 0x30));
}
static bool pad_input(int p)
{
    bool v = (pad[p] >> 6 & 1) && !in_reset(RST_PADS) && board_gpio_level(p) == 1;
    u32 io = io_ctrl[p] >> 16 & 3;
    return io == 1 ? !v : io == 2 ? false : io == 3 ? true : v;
}
static void pio_input(void);
static void iic_edge(int p);
void chip_pad_changed(int p)
{
    bool v = pad_input(p);
    pin_in[p] = v;
    if (v == level_was[p]) return;
    level_was[p] = v;
    iic_edge(p);
    u32 sh = (u32)(p & 7) * 4;
    intr[p >> 3] = (intr[p >> 3] & ~(3u << sh)) | (v ? 2u : 1u) << sh;
    intr[p >> 3] |= (v ? 8u : 4u) << sh;
    io_irq();
}
static void pads_all(void) { for (int p = 0; p < 30; p++) { pad_drive(p); chip_pad_changed(p); } }
static void per_set(int p, int f, int out, int oe)
{
    if (per[p][f].out == out && per[p][f].oe == oe) return;
    per[p][f].out = (u8)out; per[p][f].oe = (u8)oe;
    if ((int)(io_ctrl[p] & 31) == f) pad_drive(p);
}
void gpio_out_op(int what, u64 mask, u64 value)
{
    pin_write(2 + (what != 0));
    u32 *w = what ? &sio_oe : &sio_out, old = *w, v = (old & ~(u32)mask) | ((u32)value & (u32)mask), ch = (old ^ v) & 0x3fffffffu;
    *w = v;
    for (; ch; ch &= ch - 1) {
        int p = __builtin_ctz(ch);
        if ((io_ctrl[p] & 31) == F_SIO) pad_drive(p);
    }
}
u32 sio_in(void) { u32 v = 0; for (int p = 0; p < 30; p++) v |= (u32)pin_in[p] << p; return v; }

/* ---- SPI0: PL022, Motorola format, master. Bit by bit at its pins, which are GPIO 20 to 23 or any other set of the SPI function */
static struct { u32 cr0, cr1, cpsr, imsc; u16 tx[8], rx[8]; int nt, nr, bit; u32 sh; bool busy, ror; event ev; } spi;
static int spi_pin(int role)        /* role: 0 RX, 1 CSn, 2 SCK, 3 TX: the pin that has been given to SPI0 for it */
{
    static const int base[4] = {0, 4, 16, 20};
    int found = -1;
    for (int i = 0; i < 4; i++) if ((io_ctrl[base[i] + role] & 31) == F_SPI) found = base[i] + role;
    return found;
}
static void spi_out(int role, int v) { static const int base[4] = {0, 4, 16, 20}; for (int i = 0; i < 4; i++) per_set(base[i] + role, F_SPI, v, 1); }
static u32 spi_half(void) { return t_peri * (spi.cpsr & 254) * ((spi.cr0 >> 8 & 255) + 1) / 2; }
static void spi_step(void *x);
static void spi_go(void)
{
    if (spi.busy || !spi.nt || !(spi.cr1 & 2) || in_reset(RST_SPI0)) return;
    if (!t_peri) { stop("SPI0 is used and clk_peri stands still"); return; }
    if (!(spi.cpsr & 254)) { stop("SPI0 is used with its prescaler at 0"); return; }
    if ((spi.cr0 & 0xf) != 7) { stop("SPI0: %u bits a frame is not modelled", (spi.cr0 & 15) + 1); return; }
    if (spi.cr0 & 0xf0) { stop("SPI0: only mode 0 of Motorola's format is modelled"); return; }
    spi.busy = true;
    spi.sh = spi.tx[0];
    memmove(spi.tx, spi.tx + 1, sizeof spi.tx - 2);
    spi.nt--;
    spi.bit = 0;
    spi_out(1, 0);
    spi_out(3, spi.sh >> 7 & 1);
    event_at(&spi.ev, now + spi_half(), spi_step, NULL);
}
static void spi_step(void *x)
{
    (void)x;
    if (!(spi.bit & 1)) {           /* the rising edge: both sides sample. The PL022 takes MISO as it was just before */
        int m = spi_pin(0);
        int v = spi.cr1 & 1 ? (int)(spi.sh >> 7 & 1) : m >= 0 ? pin_in[m] : 0;      /* LBM: its output led back inside */
        spi_out(2, 1);
        spi.sh = spi.sh << 1 | (u32)v;
    } else {
        spi_out(2, 0);
        if (spi.bit == 15) {
            if (spi.nr < 8) spi.rx[spi.nr++] = spi.sh & 0xff; else spi.ror = true;
            spi.busy = false;
            if (spi.nt) spi_go(); else spi_out(1, 1);
            return;
        }
        spi_out(3, spi.sh >> 7 & 1);
    }
    spi.bit++;
    event_at(&spi.ev, now + spi_half(), spi_step, NULL);
}
static u32 spi_read(u32 r)
{
    switch (r) {
    case 0: return spi.cr0;
    case 4: return spi.cr1;
    case 8: { u32 v = spi.rx[0]; if (spi.nr) { memmove(spi.rx, spi.rx + 1, sizeof spi.rx - 2); spi.nr--; } return v; }
    case 0xc: return (u32)!spi.nt | (u32)(spi.nt < 8) << 1 | (u32)(spi.nr > 0) << 2 | (u32)(spi.nr == 8) << 3 | (u32)(spi.busy || spi.nt) << 4;
    case 0x10: return spi.cpsr;
    case 0x18: return spi.ror;
    case 0xfe0: return 0x22; case 0xfe4: return 0x10; case 0xfe8: return 0x34;
    }
    return *cell(0x40080000 + r);
}
static void spi_write(u32 r, u32 v)
{
    switch (r) {
    case 0: spi.cr0 = v & 0xffff; return;
    case 4: spi.cr1 = v & 15; if (v & 4) stop("SPI0 as a slave is not modelled"); spi_go(); return;
    case 8:
        if (spi.nt == 8) { finding("chip", "a byte is written to SPI0 with its FIFO full, and lost"); return; }
        spi.tx[spi.nt++] = (u16)v;
        spi_go();
        return;
    case 0x10: spi.cpsr = v & 255; return;
    case 0x20: if (v & 1) spi.ror = false; return;
    }
    *cell(0x40080000 + r) = v;
}

/* ---- I2C0: DW_apb_i2c as a master. Bit by bit; SCL's times are counted from the level the pin really has */
static struct {
    u32 con, tar, hcnt[2], lcnt[2], hold, spk, enable, raw, mask, abrt, rx_tl, tx_tl;
    u16 tx[16], rx[16];
    int nt, nr, bit, phase;
    u32 cmd;
    bool active, addressing, reading, wait_high, aborted, busy;
    u8 sh, was;                     /* busy: a START was seen, and no STOP yet. was: the wires, SDA in bit 0 */
    event ev;
    u64 waited;
} iic;
enum { IP_START, IP_LOW, IP_HIGH, IP_STOP_LOW, IP_STOP_HIGH, IP_BUF, IP_RESTART_LOW, IP_RESTART_HIGH };
static void iic_pin(int scl, int low) { for (int p = scl; p < 30; p += 4) per_set(p, F_I2C, 0, low); }
static int iic_level(int scl)       /* "the logical OR of these GPIO inputs" (data sheet 9.4): with no pin of its own a wire is low */
{
    int v = 0;
    for (int p = scl; p < 30; p += 4) if ((io_ctrl[p] & 31) == F_I2C && pin_in[p]) v = 1;
    return v;
}
/* A START at its pins, whoever made it, and the bus is taken until a STOP (data sheet 12.2.8): the block then begins nothing. Switching it off and on, as the SDK does
 * before every transfer, does not help, only its reset; and SDA's pin given to another block is such a START. BenchPower saw both on a real RP2354A (its
 * firmware/owl, 2026-12-25), and this model is BenchPower's. */
static void iic_edge(int p)
{
    if ((p & 3) > 1 || in_reset(RST_I2C0)) return;
    u8 is = (u8)(iic_level(0) | iic_level(1) << 1), was = iic.was;
    iic.was = is;
    if ((is & 2) && (was & 2) && ((is ^ was) & 1)) iic.busy = !(is & 1);
}
static u32 iic_h(void) { return ((iic.con >> 1 & 3) == 1 ? iic.hcnt[0] : iic.hcnt[1]) + iic.spk + 3; }    /* data sheet 12.2.14: +SPKLEN+7 with the filter's 4 in our rise */
static u32 iic_l(void) { return ((iic.con >> 1 & 3) == 1 ? iic.lcnt[0] : iic.lcnt[1]) + 1; }
static void iic_step(void *x);
static void iic_in(u32 cycles, int phase) { iic.phase = phase; event_at(&iic.ev, now + (u64)cycles * t_sys, iic_step, NULL); }
static void iic_irq(void)
{
    u32 r = iic.raw | (u32)(iic.nt <= (int)iic.tx_tl) << 4 | (u32)(iic.nr > (int)iic.rx_tl) << 2;
    cpu_irq(36, r & iic.mask);
}
/* TX_EMPTY with TX_EMPTY_CTRL: only when the shift register has finished too */
static bool iic_tx_empty(void) { return iic.nt <= (int)iic.tx_tl && (!(iic.con >> 8 & 1) || !iic.active || iic.bit == 99 || iic.phase == IP_BUF || iic.phase == IP_STOP_LOW || iic.phase == IP_STOP_HIGH); }
static u32 iic_raw(void) { return iic.raw | (u32)iic_tx_empty() << 4 | (u32)(iic.nr > (int)iic.rx_tl) << 2; }
static void iic_sda_out(void)       /* the bit that comes now: SDA changes a hold time after SCL's fall */
{
    int low;
    if (iic.bit == 8) low = iic.reading && !iic.addressing && !(iic.cmd >> 9 & 1) && !(iic.nt && (iic.tx[0] >> 8 & 5) != 1);    /* ACK, but for the last byte */
    else if (iic.addressing || !iic.reading) low = !(iic.sh >> (7 - iic.bit) & 1);
    else low = 0;
    iic_pin(0, low);
}
static event iic_hold;
static void iic_hold_due(void *x) { (void)x; iic_sda_out(); }
static void iic_next_byte(void)
{
    iic.cmd = iic.tx[0];
    memmove(iic.tx, iic.tx + 1, sizeof iic.tx - 2);
    iic.nt--;
    iic.reading = iic.cmd >> 8 & 1;
    iic.sh = (u8)iic.cmd;
    iic.bit = 0;
    iic.addressing = false;
}
static void iic_go(void)
{
    if (iic.active || !(iic.enable & 1) || !iic.nt || in_reset(RST_I2C0) || iic.aborted) return;
    if (iic_level(0) == 0 || iic_level(1) == 0 || (iic.busy && iic.phase != IP_RESTART_HIGH)) { event_at(&iic.ev, now + US(1), iic_step, NULL); iic.phase = IP_BUF; return; }     /* waits for a free bus */
    iic.active = true;
    iic.raw |= 1u << 10;
    iic.addressing = true;
    iic.reading = iic.tx[0] >> 8 & 1;
    iic.sh = (u8)((iic.tar & 127) << 1 | iic.reading);
    iic.bit = 0;
    iic_pin(0, 1);                  /* START: SDA falls while SCL is high */
    iic_in(iic_h(), IP_START);
}
static void iic_low(void)           /* SCL falls; the next bit follows */
{
    iic_pin(1, 1);
    event_at(&iic_hold, now + (u64)((iic.hold & 0xffff) ? iic.hold & 0xffff : 1) * t_sys, iic_hold_due, NULL);
    iic_in(iic_l(), IP_LOW);
}
static void iic_step(void *x)
{
    (void)x;
    switch (iic.phase) {
    case IP_BUF:
        iic.active = false;
        iic_go();
        return;
    case IP_START:
        iic_low();
        return;
    case IP_LOW: case IP_STOP_LOW: case IP_RESTART_LOW:                 /* let SCL go, and count from when it is up */
        if (!iic.wait_high) { iic_pin(1, 0); iic.wait_high = true; iic.waited = now; }
        if (!iic_level(1)) {
            if (now - iic.waited > MS(20)) finding("i2c", "SCL does not go up when the controller lets it go");
            event_at(&iic.ev, now + 4 * t_sys, iic_step, NULL);
            return;
        }
        iic.wait_high = false;
        iic_in(iic_h(), iic.phase + (iic.phase == IP_LOW ? IP_HIGH - IP_LOW : 1));
        return;
    case IP_HIGH: {
        int v = iic_level(0);
        if (iic.bit < 8) {
            if (iic.reading && !iic.addressing) iic.sh = (u8)(iic.sh << 1 | v);
            else if (!v && iic.sh >> (7 - iic.bit) & 1) {               /* it let go, and somebody else holds the wire */
                iic.abrt = 1u << 12;                                    /* ARB_LOST */
                goto abort;
            }
            iic.bit++;
            iic_low();
            return;
        }
        if (iic.addressing) {
            if (v) { iic.abrt = 1; goto abort; }                        /* 7B_ADDR_NOACK */
            iic_next_byte();
            iic_low();
            return;
        }
        if (iic.reading) { if (iic.nr < 16) iic.rx[iic.nr++] = iic.sh; else iic.raw |= 2; }
        else if (v) { iic.abrt = 8; goto abort; }                       /* TXDATA_NOACK */
        if (iic.cmd >> 9 & 1) { iic_pin(1, 1); iic_pin(0, 1); iic_in(iic_l(), IP_STOP_LOW); iic_irq(); return; }
        if (!iic.nt) {                                                  /* nothing to do: SCL stays low until there is */
            iic_pin(1, 1);
            iic.phase = IP_START;
            iic.bit = 99;
            iic_irq();
            return;
        }
        if ((iic.tx[0] >> 10 & 1) || (iic.tx[0] >> 8 & 1) != iic.reading) {
            iic_pin(1, 1); iic_pin(0, 0);
            iic_in(iic_l(), IP_RESTART_LOW);
            return;
        }
        iic_next_byte();
        iic_low();
        iic_irq();
        return; }
    case IP_RESTART_HIGH:
        iic.active = false;
        iic_go();
        return;
    case IP_STOP_HIGH:
        if (!iic_level(0)) iic.raw |= 1u << 9;                          /* STOP_DET is what it sees at its pins */
        iic_pin(0, 0);
        iic.active = false;
        iic_irq();
        iic_in(iic_l(), IP_BUF);
        iic.active = true;
        return;
    }
    return;
abort:
    iic.raw |= 1u << 6;
    iic.aborted = true;
    iic.nt = 0;
    iic_pin(1, 1); iic_pin(0, 1);
    iic_in(iic_l(), IP_STOP_LOW);
    iic_irq();
}
static u32 iic_read(u32 r)
{
    switch (r) {
    case 0x00: return iic.con; case 0x04: return iic.tar;
    case 0x10: { u32 v = iic.rx[0]; if (iic.nr) { memmove(iic.rx, iic.rx + 1, sizeof iic.rx - 2); iic.nr--; } return v; }
    case 0x14: return iic.hcnt[0]; case 0x18: return iic.lcnt[0]; case 0x1c: return iic.hcnt[1]; case 0x20: return iic.lcnt[1];
    case 0x2c: return iic_raw() & iic.mask; case 0x30: return iic.mask; case 0x34: return iic_raw();
    case 0x38: return iic.rx_tl; case 0x3c: return iic.tx_tl;
    case 0x40: iic.raw = 0; iic.abrt = 0; iic.aborted = false; return 0;
    case 0x54: iic.raw &= ~(1u << 6); iic.abrt = 0; iic.aborted = false; iic_irq(); return 0;
    case 0x60: iic.raw &= ~(1u << 9); iic_irq(); return 0;
    case 0x64: iic.raw &= ~(1u << 10); iic_irq(); return 0;
    case 0x6c: return iic.enable;
    case 0x70: return (u32)iic.active | (u32)(iic.nt < 16) << 1 | (u32)(iic.nt == 0) << 2 | (u32)(iic.nr > 0) << 3 | (u32)(iic.nr == 16) << 4 | (u32)iic.active << 5;
    case 0x74: return (u32)iic.nt; case 0x78: return (u32)iic.nr;
    case 0x7c: return iic.hold; case 0x80: return iic.abrt; case 0x9c: return iic.enable & 1; case 0xa0: return iic.spk;
    }
    return *cell(0x40090000 + r);
}
static void iic_write(u32 r, u32 v)
{
    switch (r) {
    case 0x00: iic.con = v; return; case 0x04: iic.tar = v; return;
    case 0x10:
        if (iic.aborted) return;                                        /* flushed until the abort is cleared */
        if (iic.nt == 16) { finding("chip", "I2C0's transmit FIFO overflows"); return; }
        iic.tx[iic.nt++] = (u16)(v & 0x7ff);
        if (iic.active && iic.bit == 99) {                              /* the transfer goes on where SCL was held low */
            if ((v >> 10 & 1) || (v >> 8 & 1) != iic.reading) { iic_pin(0, 0); iic.bit = 0; iic_in(iic_l(), IP_RESTART_LOW); }
            else { iic_next_byte(); iic_low(); }
        } else iic_go();
        iic_irq();
        return;
    case 0x14: iic.hcnt[0] = v; return; case 0x18: iic.lcnt[0] = v; return; case 0x1c: iic.hcnt[1] = v; return; case 0x20: iic.lcnt[1] = v; return;
    case 0x30: iic.mask = v; iic_irq(); return; case 0x38: iic.rx_tl = v; return; case 0x3c: iic.tx_tl = v; return;
    case 0x6c:
        iic.enable = v & 3;
        if (!(v & 1)) {
            /* The SDK switches the block off and on at the start of every transfer to change the address: between two without a STOP the block
             * holds SCL low and goes on doing so, and after a read the last STOP may still be under way: that is finished, and in the middle
             * of a byte a STOP follows it. An assumption: the data sheet says "after the current transfer is complete" and shows no waveform. */
            iic.nt = iic.nr = 0;
            iic.aborted = false;
            if (iic.active) { if (iic.bit != 99) iic.cmd |= 1u << 9; return; }
            event_off(&iic_hold); iic_pin(0, 0); iic_pin(1, 0);
        }
        return;
    case 0x7c: iic.hold = v; return; case 0xa0: iic.spk = v & 255; return;
    }
    *cell(0x40090000 + r) = v;
}

/* ---- PIO0, instruction by instruction; the other two are only stored */
typedef struct {
    u32 clkdiv, execctrl, shiftctrl, pinctrl, tx[8], rx[8], x, y, osr, isr;
    int nt, nr, osr_n, isr_n, pc;
    bool on, stalled, extra;
    u32 exec;
    u64 next, frac;
    event ev;
} sm_t;
static struct { u32 ctrl, fdebug, irq, mem[32], bypass; sm_t sm[4]; } pio;
static void sm_step(void *arg);
static u64 sm_len(sm_t *s, u32 cycles)
{
    u64 d = (u64)(s->clkdiv >> 16 ? s->clkdiv >> 16 : 65536) * 256 + (s->clkdiv >> 8 & 255), t = s->frac + d * cycles;
    s->frac = t & 255;                                                  /* the fractional divider: some cycles a clock longer */
    return (t >> 8) * t_sys;
}
static int sm_depth(sm_t *s, bool tx) { bool jt = s->shiftctrl >> 30 & 1, jr = s->shiftctrl >> 31 & 1; return tx ? (jt ? 8 : jr ? 0 : 4) : (jr ? 8 : jt ? 0 : 4); }
static void sm_pins(u32 base, u32 n, u32 v, int what)                   /* what: 0 levels, 1 directions */
{
    for (u32 i = 0; i < n; i++) {
        int p = (int)(base + i) & 31;
        if (p < 30) { if (what) per_set(p, F_PIO0, per[p][F_PIO0].out, v >> i & 1); else per_set(p, F_PIO0, v >> i & 1, per[p][F_PIO0].oe); }
    }
}
static bool sm_exec(int k, u32 in)      /* false: it stalls */
{
    sm_t *s = &pio.sm[k];
    u32 op = in >> 13, arg = in & 31, side_n = s->pinctrl >> 29, ds = in >> 8 & 31;
    if (side_n) {
        bool opt = s->execctrl >> 30 & 1, dir = s->execctrl >> 29 & 1;
        u32 v = ds >> (5 - side_n), n = side_n;
        if (!opt || ds >> 4) { if (opt) { n--; v &= (1u << n) - 1; } sm_pins(s->pinctrl >> 10 & 31, n, v, dir); }
    }
    switch (op) {
    case 0: {
        bool go;
        switch (in >> 5 & 7) {
        case 0: go = true; break;
        case 1: go = !s->x; break;
        case 2: go = s->x--; break;
        case 3: go = !s->y; break;
        case 4: go = s->y--; break;
        case 5: go = s->x != s->y; break;
        case 6: go = pin_in[s->execctrl >> 24 & 31]; break;
        default: go = s->osr_n < (int)((s->shiftctrl >> 25 & 31) ? s->shiftctrl >> 25 & 31 : 32); break;
        }
        if (go) s->pc = (int)arg - 1;
        return true; }
    case 3: {
        u32 n = arg ? arg : 32, th = s->shiftctrl >> 25 & 31, v;
        if (s->shiftctrl >> 17 & 1 && s->osr_n >= (int)(th ? th : 32)) {
            if (!s->nt) { pio.fdebug |= 1u << (24 + k); return false; }
            s->osr = s->tx[0]; memmove(s->tx, s->tx + 1, sizeof s->tx - 4); s->nt--; s->osr_n = 0;
        }
        if (s->shiftctrl >> 19 & 1) { v = n == 32 ? s->osr : s->osr & ((1u << n) - 1); s->osr = n == 32 ? 0 : s->osr >> n; }
        else { v = n == 32 ? s->osr : s->osr >> (32 - n); s->osr = n == 32 ? 0 : s->osr << n; }
        s->osr_n += (int)n; if (s->osr_n > 32) s->osr_n = 32;
        switch (in >> 5 & 7) {
        case 0: sm_pins(s->pinctrl & 31, s->pinctrl >> 20 & 63, v, 0); break;
        case 1: s->x = v; break;
        case 2: s->y = v; break;
        case 3: break;
        case 4: sm_pins(s->pinctrl & 31, s->pinctrl >> 20 & 63, v, 1); break;
        case 5: s->pc = (int)(v & 31) - 1; break;
        default: stop("PIO: OUT to %u is not modelled", in >> 5 & 7);
        }
        return true; }
    case 4:
        if (in & 0x80) {                                                /* PULL */
            if (!s->nt) { if (in & 0x20) return false; s->osr = s->x; }
            else { s->osr = s->tx[0]; memmove(s->tx, s->tx + 1, sizeof s->tx - 4); s->nt--; }
            s->osr_n = 0;
            return true;
        }
        break;
    case 5: {
        u32 v; bool ok = true;
        switch (in & 7) { case 1: v = s->x; break; case 2: v = s->y; break; case 3: v = 0; break; case 6: v = s->isr; break; case 7: v = s->osr; break; default: v = 0; ok = false; }
        u32 o = in >> 3 & 3; if (o == 1) v = ~v; else if (o) ok = false;
        switch (in >> 5 & 7) { case 1: s->x = v; break; case 2: s->y = v; break; case 7: s->osr = v; s->osr_n = 0; break; default: ok = false; }
        if (ok) return true;
        break; }
    case 7: {
        u32 b = s->pinctrl >> 5 & 31, n = s->pinctrl >> 26 & 7;
        switch (in >> 5 & 7) {
        case 0: sm_pins(b, n, arg, 0); return true;
        case 1: s->x = arg; return true;
        case 2: s->y = arg; return true;
        case 4: sm_pins(b, n, arg, 1); return true;
        }
        break; }
    }
    stop("PIO0 meets an instruction that is not modelled: %04x", in);
    return true;
}
static void sm_run(int k) { sm_t *s = &pio.sm[k]; if (s->on && !s->stalled) event_at(&s->ev, s->next > now ? s->next : now, sm_step, (void *)(intptr_t)k); else event_off(&s->ev); }
static void sm_step(void *arg)
{
    int k = (int)(intptr_t)arg;
    sm_t *s = &pio.sm[k];
    u32 in = pio.mem[s->pc & 31];
    if (!sm_exec(k, in)) { s->stalled = true; s->next = now; return; }
    if (s->pc == (int)(s->execctrl >> 12 & 31)) s->pc = (int)(s->execctrl >> 7 & 31); else s->pc = (s->pc + 1) & 31;
    u32 side_n = s->pinctrl >> 29, delay = in >> 8 & 31 & ((1u << (5 - side_n)) - 1);
    s->next = now + sm_len(s, 1 + delay);
    sm_run(k);
}
static void sm_wake(int k)              /* something may have ended its stall: it looks again at its next clock */
{
    sm_t *s = &pio.sm[k];
    if (!s->stalled || !s->on) return;
    s->stalled = false;
    u64 l = sm_len(s, 1);
    s->next = s->next + ((now - s->next) / l + 1) * l;
    sm_run(k);
}
static u32 pio_read(u32 r)
{
    if (r == 0) return pio.ctrl & 15;
    if (r == 4) { u32 v = 0; for (int k = 0; k < 4; k++) { sm_t *s = &pio.sm[k]; v |= (u32)(s->nr >= sm_depth(s, false)) << k | (u32)!s->nr << (8 + k) | (u32)(s->nt >= sm_depth(s, true)) << (16 + k) | (u32)!s->nt << (24 + k); } return v; }
    if (r == 8) return pio.fdebug;
    if (r == 0xc) { u32 v = 0; for (int k = 0; k < 4; k++) v |= ((u32)pio.sm[k].nt | (u32)pio.sm[k].nr << 4) << 8 * k; return v; }
    if (r == 0x30) return pio.irq;
    if (r == 0x38) return pio.bypass;
    if (r == 0x3c || r == 0x40) { u32 v = 0; for (int p = 0; p < 30; p++) v |= (u32)(r == 0x3c ? per[p][F_PIO0].out : per[p][F_PIO0].oe) << p; return v; }
    if (r == 0x44) return 32u << 16 | 4 << 8 | 4 | 1u << 28;
    if (r >= 0xc8 && r < 0x128) {
        sm_t *s = &pio.sm[(r - 0xc8) / 24];
        switch ((r - 0xc8) % 24) { case 0: return s->clkdiv; case 4: return s->execctrl | (u32)s->stalled << 31; case 8: return s->shiftctrl; case 12: return (u32)s->pc; case 16: return pio.mem[s->pc & 31]; default: return s->pinctrl; }
    }
    return *cell(0x50200000 + r);
}
static void pio_write(u32 r, u32 v)
{
    if (r == 0) {
        pio.ctrl = v & 15;
        for (int k = 0; k < 4; k++) {
            sm_t *s = &pio.sm[k];
            if (v >> (4 + k) & 1) { s->osr_n = 32; s->isr_n = 0; s->isr = 0; s->stalled = false; }
            if (v >> (8 + k) & 1) s->frac = 0;
            bool on = v >> k & 1;
            if (on && !s->on) { s->next = now + t_sys; s->stalled = false; }
            s->on = on;
            sm_run(k);
        }
        return;
    }
    if (r == 8) { pio.fdebug &= ~v; return; }
    if (r >= 0x10 && r < 0x20) {
        int k = (int)(r - 0x10) / 4; sm_t *s = &pio.sm[k];
        if (s->nt >= sm_depth(s, true)) { pio.fdebug |= 1u << (16 + k); finding("chip", "PIO0's transmit FIFO overflows"); return; }
        s->tx[s->nt++] = v; sm_wake(k); return;
    }
    if (r == 0x30) { pio.irq &= ~v; return; }
    if (r == 0x38) { pio.bypass = v; return; }
    if (r >= 0x48 && r < 0xc8) { pio.mem[(r - 0x48) / 4] = v & 0xffff; return; }
    if (r >= 0xc8 && r < 0x128) {
        int k = (int)(r - 0xc8) / 24; sm_t *s = &pio.sm[k];
        switch ((r - 0xc8) % 24) {
        case 0: s->clkdiv = v; return;
        case 4: s->execctrl = v & 0x7fffffff; return;
        case 8: if ((v ^ s->shiftctrl) >> 30) s->nt = s->nr = 0; s->shiftctrl = v; return;
        case 16: { int pc = s->pc; if (!sm_exec(k, v)) finding("chip", "a PIO instruction by hand stalls"); if (s->pc != pc) s->pc++; return; }
        case 20: s->pinctrl = v; return;
        }
        return;
    }
    *cell(0x50200000 + r) = v;
}
u32 chip_led_bit_ns10(void) { sm_t *s = &pio.sm[0]; return s->clkdiv >> 8; }

/* ---- a block's reset */
static void block_reset(int b)
{
    switch (b) {
    case RST_IO: for (int p = 0; p < 30; p++) io_ctrl[p] = 31; memset(intr, 0, sizeof intr); memset(inte, 0, sizeof inte); memset(intf, 0, sizeof intf); io_irq(); pads_all(); break;
    case RST_PADS: for (int p = 0; p < 30; p++) { pad[p] = 0x116; pad_latch[p] = 2u << 2 | 0x10; } pads_all(); break;
    case RST_SPI0: event_off(&spi.ev); memset(&spi, 0, sizeof spi); for (int p = 0; p < 30; p++) per[p][F_SPI].oe = per[p][F_SPI].out = 0; break;
    case RST_I2C0:
        event_off(&iic.ev); event_off(&iic_hold); memset(&iic, 0, sizeof iic);
        iic.was = 3; iic.con = 0x65; iic.tar = 0x55; iic.hcnt[0] = 0x28; iic.lcnt[0] = 0x2f; iic.hcnt[1] = 6; iic.lcnt[1] = 0xd; iic.hold = 1; iic.spk = 7; iic.mask = 0x8ff;
        iic_pin(0, 0); iic_pin(1, 0); cpu_irq(36, false);
        break;
    case RST_PIO0:
        for (int k = 0; k < 4; k++) event_off(&pio.sm[k].ev);
        memset(&pio, 0, sizeof pio);
        for (int k = 0; k < 4; k++) { pio.sm[k].clkdiv = 0x10000; pio.sm[k].execctrl = 0x1f000; pio.sm[k].shiftctrl = 0xc0000; pio.sm[k].pinctrl = 0x14000000; pio.sm[k].osr_n = 32; }
        for (int p = 0; p < 30; p++) per_set(p, F_PIO0, 0, 0);
        break;
    case RST_PLL_SYS: case RST_PLL_USB: memset(&pll[b - RST_PLL_SYS], 0, sizeof pll[0]); pll[b - RST_PLL_SYS].pwr = 0x2d; pll[b - RST_PLL_SYS].cs = 1; break;
    case RST_TIMER0: case RST_TIMER1: { timer *t = &tm[b - RST_TIMER0]; for (int i = 0; i < 4; i++) event_off(&t->ev[i]); memset(t, 0, sizeof *t); timer_irq(b - RST_TIMER0); break; }
    case RST_USB: usb_reset(); break;
    }
}
static void resets_write(u32 v)
{
    u32 rose = v & ~resets, fell = resets & ~v;
    resets = v & 0x1fffffff;
    for (int b = 0; b < 29; b++) {
        if (rose >> b & 1) block_reset(b);
        if (fell >> b & 1 && (b == RST_TIMER0 || b == RST_TIMER1)) { tm[b - RST_TIMER0].from = now; tm[b - RST_TIMER0].runs = true; }
    }
    pads_all();
}

/* ---- the boot ROM's own things: OTP, QMI, SHA-256, TRNG */
#include "bootdev.h"

/* ---- the map */
static u32 fc_khz(u32 source)       /* CLOCKS_FC0_SRC: 8 clk_ref, 9 clk_sys, 11 clk_usb. A clock's length in ticks of 1/12 ps */
{
    return source == 9 ? (u32)(12000000000ull / t_sys / 1000) : source == 11 ? 48000 : source == 8 ? 12000 : 0;
}
static u32 per_read(u32 a)
{
    u32 r = a & 0xfff;
    switch (a >> 15) {
    case 0x40000000 >> 15: return r == 0 ? 0x20004927 : r == 0x14 ? 1u << 1 | 1 : 0;            /* SYSINFO: RP2350, an ASIC; A2 is 2 */
    case 0x40010000 >> 15:
        switch (r) {
        case 0x30: return clk_ref_ctrl; case 0x34: return clk_div[0] ? clk_div[0] : 0x10000; case 0x38: return 1u << (clk_ref_ctrl & 3);
        case 0x3c: return clk_sys_ctrl; case 0x44: return 1u << (clk_sys_ctrl & 1); case 0x48: return clk_peri_ctrl | (clk_peri_ctrl >> 11 & 1) << 28;
        case 0x40: case 0x4c: case 0x58: case 0x64: case 0x70: return *cell(a) ? *cell(a) : 0x10000;
        case 0x50: case 0x5c: case 0x68: case 0x74: return 1;
        case 0x54: case 0x60: case 0x6c: return *cell(a) | (*cell(a) >> 11 & 1) << 28;
        case 0x88: return 0;
        case 0xa4: return 1u << 4 | 1;                                                     /* the frequency counter: done, and right */
        case 0xa8: return fc_khz(*cell(0x400100a0)) << 5;
        }
        return *cell(a);
    case 0x40018000 >> 15: return r == 8 ? psm_wdsel : r == 12 ? 0x1ffffff : *cell(a);
    case 0x40020000 >> 15: return r == 0 ? resets : r == 8 ? ~resets & 0x1fffffff : *cell(a);
    case 0x40028000 >> 15:
        if (r < 0xf0) {
            int p = (int)(r >> 3);
            if (r & 4) return io_ctrl[p];
            return (u32)pin_in[p] << 17 | (u32)((pad_latch[p] & 3) == 2) << 9 | (u32)((pad_latch[p] & 3) != 0) << 13;
        }
        if (r >= 0x230 && r < 0x240) return intr[(r - 0x230) / 4];
        if (r >= 0x248 && r < 0x258) return inte[(r - 0x248) / 4];
        if (r >= 0x260 && r < 0x270) return intf[(r - 0x260) / 4];
        if (r >= 0x278 && r < 0x288) return (intr[(r - 0x278) / 4] & inte[(r - 0x278) / 4]) | intf[(r - 0x278) / 4];
        return *cell(a);
    case 0x40038000 >> 15: return r >= 4 && r < 0x7c ? pad[(r - 4) / 4] : *cell(a);
    case 0x40048000 >> 15:
        if (r == 4) return (u32)xosc_stable() << 31 | xosc_on << 12;
        return *cell(a);
    case 0x40050000 >> 15: case 0x40058000 >> 15: {
        int k = a >> 15 & 1;
        return r == 0 ? pll[k].cs | (u32)(pll[k].lock && now >= pll[k].lock) << 31 : r == 4 ? pll[k].pwr : r == 8 ? pll[k].fb : r == 12 ? pll[k].prim : 0; }
    case 0x40080000 >> 15: return spi_read(r);
    case 0x40090000 >> 15: return iic_read(r);
    case 0x400b0000 >> 15: return timer_read(0, r);
    case 0x400b8000 >> 15: return timer_read(1, r);
    case 0x400d8000 >> 15:
        if (r == 0) return (wd.ctrl & 0xff000000) | wd_left();
        if (r == 8) return wd.reason;
        if (r >= 12 && r < 44) return wd.scratch[(r - 12) / 4];
        return 0;
    case 0x40108000 >> 15:
        if (r < 0x48) { u32 k = r / 12; return r % 12 == 0 ? (tick_ctrl[k] & 1) | (tick_ctrl[k] & 1) << 1 : r % 12 == 4 ? tick_cycles[k] : 0; }
        return 0;
    case 0x50200000 >> 15: return pio_read(r);
    }
    if (boot_block(a)) return boot_read(a);
    note(a, 'r');
    return *cell(a);
}
static void per_write(u32 a, u32 v, int op)
{
    u32 r = a & 0xfff;
    switch (a >> 15) {
    case 0x40010000 >> 15:
        *cell(a) = v;
        if (r == 0x30) clk_ref_ctrl = v; else if (r == 0x34) clk_div[0] = v; else if (r == 0x3c) clk_sys_ctrl = v; else if (r == 0x48) clk_peri_ctrl = v;
        for (int k = 0; k < 2; k++) tm[k].base = timer_now(k), tm[k].from = now;
        clocks();
        for (int k = 0; k < 2; k++) for (int i = 0; i < 4; i++) timer_arm(k, i);
        if (wd.ctrl >> 30 & 1) wd_set(wd_left());
        return;
    case 0x40018000 >> 15: if (r == 8) psm_wdsel = v; else { *cell(a) = v; if (v) note(a, 'w'); } return;
    case 0x40020000 >> 15: if (r == 0) resets_write(v); else *cell(a) = v; return;
    case 0x40028000 >> 15:
        pin_write(0);
        if (r < 0xf0) { if (r & 4) { io_ctrl[r >> 3] = v; pad_drive((int)(r >> 3)); chip_pad_changed((int)(r >> 3)); iic_edge((int)(r >> 3)); } return; }
        if (r >= 0x230 && r < 0x240) { intr[(r - 0x230) / 4] &= ~(v & 0xcccccccc); io_irq(); return; }
        if (r >= 0x248 && r < 0x258) { inte[(r - 0x248) / 4] = v; io_irq(); return; }
        if (r >= 0x260 && r < 0x270) { intf[(r - 0x260) / 4] = v; io_irq(); return; }
        *cell(a) = v;
        return;
    case 0x40038000 >> 15:
        pin_write(1);
        if (r >= 4 && r < 0x7c) { pad[(r - 4) / 4] = v & 0x1ff; pad_drive((int)(r - 4) / 4); chip_pad_changed((int)(r - 4) / 4); } else *cell(a) = v;
        return;
    case 0x40048000 >> 15:
        *cell(a) = v;
        if (r == 0) {
            bool on = (v >> 12 & 0xfff) == 0xfab;
            if (on && !xosc_on) {
                xosc_ready = board_crystal() ? now + (u64)(*cell(0x4004800c) & 0x3fff) * 256 * 1000 : NEVER;
                if (xosc_ready == NEVER) finding("clock", "the crystal oscillator is started and there is no crystal between XIN and XOUT");
            }
            xosc_on = on;
        }
        return;
    case 0x40050000 >> 15: case 0x40058000 >> 15: {
        int k = a >> 15 & 1;
        if (r == 0) pll[k].cs = v & 0x1ff; else if (r == 4) { bool was = pll[k].lock != 0; pll[k].pwr = v; pll[k].lock = v & 0x21 ? 0 : was ? pll[k].lock : now + US(60); } else if (r == 8) pll[k].fb = v; else if (r == 12) pll[k].prim = v;
        if (now >= pll[k].lock) clocks();
        return; }
    case 0x40080000 >> 15: spi_write(r, v); return;
    case 0x40090000 >> 15: iic_write(r, v); return;
    case 0x400b0000 >> 15: timer_write(0, r, v); return;
    case 0x400b8000 >> 15: timer_write(1, r, v); return;
    case 0x400d8000 >> 15:
        if (r == 0) {
            u32 left = wd_left();
            wd.ctrl = (v & 0x47000000) | left;
            if (v >> 31) { chip_reset(1); wd.reason = 2; return; }
            wd_set(left);
        } else if (r == 4) {
            if (chip_fed && now - chip_fed > chip_fed_gap) chip_fed_gap = now - chip_fed;
            chip_fed = now;
            wd_set(v & 0xffffff);
        } else if (r >= 12 && r < 44) wd.scratch[(r - 12) / 4] = v;
        return;
    case 0x40108000 >> 15:
        if (r < 0x48) {
            u32 k = r / 12;
            for (int t = 0; t < 2; t++) tm[t].base = timer_now(t), tm[t].from = now;
            if (r % 12 == 0) tick_ctrl[k] = v & 1; else if (r % 12 == 4) tick_cycles[k] = v & 0x1ff;
            for (int t = 0; t < 2; t++) for (int i = 0; i < 4; i++) timer_arm(t, i);
            if (k == 4 && wd.ctrl >> 30 & 1) wd_set(wd_left());
        }
        return;
    case 0x50200000 >> 15: pio_write(r, v); return;
    }
    (void)op;
    if (boot_block(a)) { boot_write(a, v); return; }
    note(a, 'w');
    *cell(a) = v;
}

static u32 divider[8];
static u32 spinlocks;
static u32 sio_read(u32 r)
{
    switch (r) {
    case 0x000: return 0;                               /* CPUID */
    case 0x004: return sio_in();
    case 0x008: return (u32)board_bootsel() << 27 | 1u << 28;       /* GPIO_HI_IN: QSPI_SS; SD0 up, SD1 down */
    case 0x010: return sio_out; case 0x030: return sio_oe;
    case 0x014: case 0x034: return divider[r >> 5 & 1];
    case 0x050: return 2;                               /* FIFO: empty, ready */
    case 0x058: return 0;
    case 0x05c: return spinlocks;
    case 0x1a0: return 0;
    }
    if (r >= 0x100 && r < 0x180) { u32 b = 1u << (r - 0x100) / 4; if (spinlocks & b) return 0; spinlocks |= b; return b; }
    note(0xd0000000 + r, 'r');
    return 0;
}
static void sio_write(u32 r, u32 v)
{
    switch (r) {
    case 0x010: gpio_out_op(0, 0xffffffff, v); return;
    case 0x018: gpio_out_op(0, v, v); return;
    case 0x020: gpio_out_op(0, v, 0); return;
    case 0x028: gpio_out_op(0, v, ~sio_out); return;
    case 0x030: gpio_out_op(1, 0xffffffff, v); return;
    case 0x038: gpio_out_op(1, v, v); return;
    case 0x040: gpio_out_op(1, v, 0); return;
    case 0x048: gpio_out_op(1, v, ~sio_oe); return;
    case 0x014: divider[0] = v; return; case 0x034: divider[1] = v; return;
    case 0x050: case 0x054: return;
    }
    if (r >= 0x100 && r < 0x180) { spinlocks &= ~(1u << (r - 0x100) / 4); return; }
    note(0xd0000000 + r, 'w');
}

void ppb_byte(u32 a, u32 v);
u32 io_read(u32 a, int size)
{
    u32 w = a & ~3u, v;
    if (a < ROM_SIZE) memcpy(&v, rom + w, 4);
    else if (a >> 28 == 0xe) v = ppb_read(w);
    else if (a >> 28 == 0xd) v = sio_read((w & 0x1ffff) >= 0x1b0 && (w & 0x1ffff) < 0x1c0 ? 0x1a0 : w & 0xffff);
    else if (a >> 12 == 0x50100) memcpy(&v, usb_dpram + (w & 0xfff), 4);
    else if (a >> 12 >= 0x50110 && a >> 12 < 0x50114) v = usb_read(w & 0xfff, size);
    else if ((a & 0xffff0000u) == 0x400e0000u) v = bootram[w >> 2 & 0x3ff];
    else if (boot_window(a)) v = boot_window_read(w);
    else if (a >> 28 == 4 || a >> 28 == 5) v = per_read(w & ~0x3000u);
    else { stop("nothing answers at %08x: a read by the instruction near %08x", a, cpu.r[15]); return 0; }
    return v >> 8 * (a & 3);
}
void io_write(u32 a, u32 v, int size)
{
    if (a >> 28 == 0xe) { if (size == 1) ppb_byte(a, v); else ppb_write(a & ~3u, v); return; }
    if (a >> 12 == 0x50100) { memcpy(usb_dpram + (a & 0xfff), &v, (size_t)size); usb_write(a & 0xffc, 0, -1, size); return; }
    if (size == 1) v *= 0x01010101u; else if (size == 2) v *= 0x10001u;         /* the bus gives every byte lane the same */
    u32 w = a & ~3u;
    int op = a >> 12 & 3;
    if (a >> 28 == 0xd) { sio_write(w & 0xffff, v); return; }
    if (size < 4 && (((a & 0xffff0000u) == 0x400e0000u && !op) || (a >= 0x13ffc000 && a < 0x14000000))) {     /* these two are memories: the other bytes stay */
        u32 *b = a >> 28 == 4 ? &bootram[w >> 2 & 0x3ff] : &xip_ram[(w & 0x3fff) >> 2], m = (size == 1 ? 255u : 65535u) << 8 * (a & 3);
        *b = (*b & ~m) | (v & m);
        return;
    }
    if ((a & 0xffff0000u) == 0x400e0000u) {
        u32 *b = &bootram[w >> 2 & 0x3ff];
        *b = op == 1 ? *b ^ v : op == 2 ? *b | v : op == 3 ? *b & ~v : v;
        if ((w & 0xfff) >= 0x80c && (w & 0xfff) < 0x82c) *b = 0xffffffff;       /* a boot lock is free again */
        return;
    }
    if (a >> 12 >= 0x50110 && a >> 12 < 0x50114) { usb_write(w & 0xfff, v, op, size); return; }
    if (boot_window(a)) { boot_window_write(w, v); return; }
    if (a >> 28 == 4 || a >> 28 == 5) {
        w &= ~0x3000u;
        if (op) { u32 old = per_read(w); v = op == 1 ? old ^ v : op == 2 ? old | v : old & ~v; }
        per_write(w, v, op);
        return;
    }
    if (a < 0x8000) { note(a, 'w'); return; }           /* the ROM: TinyUSB writes end point 0's control register through a null pointer, and boards run so */
    stop("nothing answers at %08x: a write of %x by the instruction near %08x", a, v, cpu.r[15]);
}

/* ---- power-up, and the watchdog's reset */
int chip_boot_rom = 1;              /* 0: start at the program's own vector table, as the boot ROM would leave it */
int chip_resets;
void chip_reset(int cause)
{
    chip_resets += cause != 0;
    u32 keep[8];
    memcpy(keep, wd.scratch, sizeof keep);
    event_off(&wd.ev);
    memset(&wd, 0, sizeof wd);
    chip_fed = 0;
    if (cause) memcpy(wd.scratch, keep, sizeof keep);
    if (cause && (psm_wdsel | 0xd) != 0x1ffffff && (psm_wdsel & 0x1ffffff) != 0x1fffffe) finding("chip", "a watchdog reset with PSM_WDSEL %07x: not everything is reset", psm_wdsel);
    if (!cause) { memset(bootram, 0, sizeof bootram); for (u32 i = 0; i < SRAM_SIZE; i++) sram[i] = (u8)(i * 167 + (i >> 8) * 59 + 13); }      /* what SRAM wakes up with */
    bootram[0x800 / 4] = bootram[0x804 / 4] = 0;        /* WRITE_ONCE0 and 1: cleared by a reset and by nothing else (data sheet, BOOTRAM) */
    for (int i = 0; i < 8; i++) bootram[0x80c / 4 + i] = 0xffffffff;
    clk_ref_ctrl = clk_sys_ctrl = clk_peri_ctrl = 0;
    memset(clk_div, 0, sizeof clk_div);
    memset(tick_ctrl, 0, sizeof tick_ctrl);
    memset(tick_cycles, 0, sizeof tick_cycles);
    for (int k = 0; k < 2; k++) for (int b = 0; b < N_BLOCK; b++) if (store[k][b]) memset(store[k][b], 0, 0x1000);
    if (!cause) { xosc_on = 0; xosc_ready = NEVER; }
    if (!cause) psm_wdsel = 0;                          /* the ROM (at 0x3e2e) reads after a watchdog's reset what that has reset, and starts over if it finds nothing (BenchPower's find) */
    sio_out = sio_oe = 0;
    spinlocks = 0;
    resets = 0x1fffffff;
    for (int b = 0; b < 29; b++) block_reset(b);
    boot_reset();
    clocks();
    cpu_reset(0);
    if (!chip_boot_rom && cause && keep[4] == 0xb007c0d3 && (keep[6] & 15) == 2) stop("the boot ROM takes over: reboot type %u, parameters %x %x", keep[6], keep[2], keep[3]);
    if (!chip_boot_rom) {           /* what the ROM leaves behind: secure, its vector table the program's, the redundancy coprocessor seeded */
        cpu_reset(0x10000000);
        extern void copro_seed(void);
        copro_seed();
        bootram[0x808 / 4] = 0;
    }
}
