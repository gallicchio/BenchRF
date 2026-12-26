/* bare.c: BenchRF's program on any board with an RP2350A, without one pin of it being touched.
 *
 * What runs is the program itself: main.c, the whole core, USB, the watchdog and the way into the bootloader, compiled as for the board. What sits at
 * BenchRF's pins is the simulator's board (firmware/test/sim_board.c, sim_rf.c, sim_flash.c), here in the chip's RAM. hal_rp2350.c leaves out everything
 * that reaches a pin, and so no code in this image writes a pad's or a pin function's register, or an output enable: all 30 GPIOs stay as the
 * chip's reset leaves them, isolated, with no output and no input buffer, which is how they are in BOOTSEL too. firmware/emu/test/test_bare.py holds it to that.
 *
 * It writes no OTP and no flash. It goes back to BOOTSEL by itself, HOME_S after it started, and after three hangs in a row (main.c).
 *
 * Lines that begin with '!' are for this file; everything else is BenchRF's own (docs/COMMANDS.md). */
#include "bare.h"
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include "board_pins.h"
#include "hal.h"
#include "hal_target.h"
#include "hardware/clocks.h"
#include "hardware/spi.h"
#include "hardware/structs/io_bank0.h"
#include "hardware/structs/m33.h"
#include "hardware/structs/pads_bank0.h"
#include "hardware/structs/pio.h"
#include "hardware/structs/sio.h"
#include "hardware/sync.h"
#include "hardware/watchdog.h"
#include "pico/platform.h"
#include "pico/stdlib.h"
#include "../test/sim.h"
#include "../test/sim_flash.h"

#define HOME_S 600

/* ---- the model's flash: 16 MB of which only what is written is kept */

#define KEPT 48
static uint8_t kept[KEPT][4096];
static uint16_t kept_at[KEPT];          /* the sector's number and 1; 0: free */
static int kept_most, kept_full;

static uint8_t *find(uint32_t at)
{
    for (int k = 0; k < KEPT; k++)
        if (kept_at[k] == at / 4096 + 1)
            return kept[k];
    return NULL;
}

uint8_t bare_look(uint32_t at)
{
    static uint32_t last = ~0u;         /* 16 MB are looked through at the start: most of it is not there, and is asked for in a row */
    static uint8_t *there;
    static uint16_t mark;
    if (at / 4096 != last || (there && kept_at[mark] != last + 1)) {
        last = at / 4096;
        there = find(at);
        mark = there ? (uint16_t)((there - kept[0]) / 4096) : 0;
    }
    return there ? there[at % 4096] : 0xff;
}

uint8_t *bare_cell(uint32_t at)
{
    static uint8_t nowhere;
    uint8_t *s = find(at);
    int used = 0;
    for (int k = 0; k < KEPT && !s; k++)
        if (!kept_at[k]) {
            kept_at[k] = (uint16_t)(at / 4096 + 1);
            s = memset(kept[k], 0xff, 4096);
            bare_look(at ^ 4096);       /* what bare_look() remembers of this sector is old */
        }
    if (!s) {
        kept_full++;                    /* the program reads back what it writes, and will say so */
        return &nowhere;
    }
    for (int k = 0; k < KEPT; k++)
        used += kept_at[k] != 0;
    if (used > kept_most)
        kept_most = used;
    return &s[at % 4096];
}

void bare_forget(uint32_t sector_at)
{
    for (int k = 0; k < KEPT; k++)
        if (kept_at[k] == sector_at / 4096 + 1)
            kept_at[k] = 0;
}

/* ---- time */

uint64_t bare_ns(void) { return time_us_64() * 1000; }
static uint64_t flash_us(void) { return time_us_64(); }
static uint32_t cycles(void) { return m33_hw->dwt_cyccnt; }
static uint32_t ns(uint32_t c) { return (uint32_t)((uint64_t)c * 1000000000 / clock_get_hz(clk_sys)); }

static uint64_t started, polled;
static uint32_t gap_us;

void bare_poll(void)
{
    uint64_t now = time_us_64();
    if (polled && now - polled > gap_us)
        gap_us = (uint32_t)(now - polled);
    polled = now;
    if (started && now - started > HOME_S * 1000000ull)
        hal_bootloader();
}

/* ---- the stack, painted at the start: 8 kB, because nothing is in SCRATCH_X, below its own 4 */

#define STACK_LOW 0x20080000u
#define STACK_TOP 0x20082000u
#define PAINT 0xa5c35a3cu

static void __attribute__((noinline)) paint(void)
{
    uint32_t here;
    for (volatile uint32_t *p = (volatile uint32_t *)STACK_LOW; (uintptr_t)p < (uintptr_t)&here - 128; p++)
        *p = PAINT;
}

static unsigned stack_used(void)
{
    const volatile uint32_t *p = (const volatile uint32_t *)STACK_LOW;
    while (*p == PAINT)
        p++;
    return STACK_TOP - (uintptr_t)p;
}

void bare_start(void)
{
    paint();
    m33_hw->demcr |= M33_DEMCR_TRCENA_BITS;
    m33_hw->dwt_ctrl |= M33_DWT_CTRL_CYCCNTENA_BITS;
    sim_board_start();
    flash_chip.now_us = flash_us;
    started = time_us_64();
}

/* ---- the lines that begin with '!' */

static void __attribute__((format(printf, 1, 2))) say(const char *format, ...)
{
    static char text[240];
    va_list v;
    va_start(v, format);
    vsnprintf(text, sizeof text, format, v);
    va_end(v);
    hal_write(text, strlen(text));
    hal_write("\n", 1);
}

/* What the 30 pins are, read and not written: how many have no function, are isolated, hear, or drive */
static void pins(void)
{
    int none = 0, isolated = 0, hears = 0, drives = 0;
    for (int p = 0; p < 30; p++) {
        none += (io_bank0_hw->io[p].ctrl & IO_BANK0_GPIO0_CTRL_FUNCSEL_BITS) == IO_BANK0_GPIO0_CTRL_FUNCSEL_VALUE_NULL;
        isolated += (pads_bank0_hw->io[p] & PADS_BANK0_GPIO0_ISO_BITS) != 0;
        hears += (pads_bank0_hw->io[p] & PADS_BANK0_GPIO0_IE_BITS) != 0;
        drives += (io_bank0_hw->io[p].status & IO_BANK0_GPIO0_STATUS_OETOPAD_BITS) != 0;
    }
    say("PINS no_function=%d isolated=%d input_on=%d driven=%d sio_oe=%08lx", none, isolated, hears, drives, (unsigned long)sio_hw->gpio_oe);
}

static void info(void)
{
    say("INFO chip=%d rom=%d up_us=%llu home_s=%d reset_reason=%lu hangs=%lu poll_gap_us=%lu watchdog_ms=%d stack=%u", rp2350_chip_version(), rp2040_rom_version(),
        (unsigned long long)(time_us_64() - started), (int)(HOME_S - (time_us_64() - started) / 1000000), (unsigned long)watchdog_hw->reason,
        (unsigned long)watchdog_hw->scratch[0], (unsigned long)gap_us, HAL_WATCHDOG_MS, stack_used());
}

static void model(void)
{
    say("MODEL undefined=%d direct=%d held=%d synth=%d reference=%d backfed=%d unlocked=%d floating=%d flash=%d latches=%ld bad_latches=%d leds=%ld kept=%d full=%d",
        S.breach.undefined, S.breach.direct, S.breach.held, S.breach.synth, S.breach.reference, S.breach.backfed, S.breach.unlocked, S.breach.floating, flash_chip.breaches,
        S.latches, S.bad_latches, S.led_frames, kept_most, kept_full);
}

static void clocks(void)
{
    uint32_t least = ~0u, most = 0, sum = 0;
    for (int k = 0; k < 1000; k++) {
        uint32_t t = cycles();
        hal_tick();
        t = cycles() - t;
        least = t < least ? t : least;
        most = t > most ? t : most;
        sum += t;
    }
    uint32_t c = cycles();
    uint64_t t = time_us_64();
    busy_wait_us(100000);
    uint32_t c2 = cycles();
    uint32_t took = (uint32_t)(time_us_64() - t);
    say("CLOCKS sys_khz=%lu usb_khz=%lu ref_khz=%lu set_hz=%lu cycles_a_ms=%lu tick_ns=%lu/%lu/%lu wanted=%d", (unsigned long)frequency_count_khz(CLOCKS_FC0_SRC_VALUE_CLK_SYS),
        (unsigned long)frequency_count_khz(CLOCKS_FC0_SRC_VALUE_CLK_USB), (unsigned long)frequency_count_khz(CLOCKS_FC0_SRC_VALUE_CLK_REF),
        (unsigned long)clock_get_hz(clk_sys), (unsigned long)((uint64_t)(c2 - c) * 1000 / took), (unsigned long)ns(least), (unsigned long)ns(sum / 1000), (unsigned long)ns(most), HAL_TICK_NS);
}

/* The calibration flash's SPI with its output led back into its input inside the block: the rate, and whether every byte comes back */
static void spi(void)
{
    static uint8_t out[1024], in[1024];
    spi_inst_t *s = SPI_INSTANCE(PIN_FL_SCK / 8 % 2);
    uint hz = spi_init(s, 20000000);
    hw_clear_bits(&spi_get_hw(s)->cr1, SPI_SSPCR1_SSE_BITS);
    hw_set_bits(&spi_get_hw(s)->cr1, SPI_SSPCR1_LBM_BITS);
    hw_set_bits(&spi_get_hw(s)->cr1, SPI_SSPCR1_SSE_BITS);
    int wrong = 0;
    uint32_t took = 0;
    for (int round = 0; round < 16; round++) {
        for (unsigned k = 0; k < sizeof out; k++)
            out[k] = (uint8_t)(k * 167 + (k >> 8) + (unsigned)round * 31);
        uint32_t t = cycles();
        spi_write_read_blocking(s, out, in, sizeof out);
        took += cycles() - t;
        for (unsigned k = 0; k < sizeof out; k++)
            wrong += in[k] != out[k];
    }
    spi_deinit(s);
    say("SPI hz=%u bytes=%u wrong=%d ns_a_byte=%lu", hz, 16 * sizeof out, wrong, (unsigned long)(ns(took / 16) / sizeof out));
}

/* The LEDs' program, its output looked at inside the PIO: how long a 0 and a 1 are high, and a bit. In steps of a loop of some 10 clocks. It is in RAM and
 * puts the bits in itself: from the flash, on the real chip, the first three had gone by before it looked (2026-12-25) */
#define SENT 0x00aa55f0u
static uint32_t __no_inline_not_in_flash_func(look_at_leds)(volatile uint32_t *into, uint32_t up[96], uint32_t down[96])
{
    const volatile uint32_t *level = &pio0_hw->dbg_padout, *clock = &m33_hw->dwt_cyccnt;
    const uint32_t mask = 1u << PIN_LED_DAT, from = *clock;
    uint32_t bits = 0;
    for (int k = 0; k < 4; k++)
        *into = SENT << 8;
    while (bits < 96) {
        do
            up[bits] = *clock;
        while (!(*level & mask) && up[bits] - from < 300000);
        do
            down[bits] = *clock;
        while (*level & mask && down[bits] - from < 300000);
        if (down[bits] - from >= 300000)
            break;
        bits++;
    }
    return bits;
}

static void leds(void)
{
    static uint32_t up[96], down[96];
    uint32_t least[2] = {~0u, ~0u}, most[2] = {0, 0}, wrong = 0;
    volatile uint32_t *into = hal_leds_unseen();
    uint32_t off = save_and_disable_interrupts();
    uint32_t bits = look_at_leds(into, up, down);
    restore_interrupts(off);
    for (uint32_t k = 0; k < bits; k++) {
        uint32_t high = ns(down[k] - up[k]);
        int one = high > 480;                           /* an LED decides between 380 and 580 */
        wrong += one != (int)(SENT >> (23 - k % 24) & 1);
        least[one] = high < least[one] ? high : least[one];
        most[one] = high > most[one] ? high : most[one];
    }
    say("LEDS bits=%lu wrong=%lu zero_ns=%lu/%lu one_ns=%lu/%lu bit_ns=%lu", (unsigned long)bits, (unsigned long)wrong, (unsigned long)least[0], (unsigned long)most[0],
        (unsigned long)least[1], (unsigned long)most[1], (unsigned long)(bits > 1 ? ns(up[bits - 1] - up[0]) / (bits - 1) : 0));
}

static void burst(int kb)
{
    static char line[65];
    for (int k = 0; k < 64; k++)
        line[k] = (char)(k < 63 ? 'A' + k % 26 : '\n');
    for (int k = 0; k < kb * 16; k++)
        if (!hal_write(line, 64))
            return;
    say("BURST end");
}

static void run(const char *line)
{
    int n = 0;
    if (!strcmp(line, "INFO"))
        info();
    else if (!strcmp(line, "PINS"))
        pins();
    else if (!strcmp(line, "MODEL"))
        model();
    else if (!strcmp(line, "CLOCKS"))
        clocks();
    else if (!strcmp(line, "SPI"))
        spi();
    else if (!strcmp(line, "LEDS"))
        leds();
    else if (sscanf(line, "BURST %d", &n) == 1 && n > 0 && n <= 4096)
        burst(n);
    else if (!strcmp(line, "HANG")) {                   /* nothing runs any more, not even an interrupt: the watchdog has to end it */
        save_and_disable_interrupts();
        for (;;)
            tight_loop_contents();
    } else if (!strcmp(line, "FAULT"))                  /* a read from where nothing is: a bus fault, which stops the processor */
        (void)*(volatile uint32_t *)0x60000000;
    else
        say("? INFO PINS MODEL CLOCKS SPI LEDS BURST kB HANG FAULT");
}

bool bare_char(char c)
{
    static char line[40];
    static unsigned n;
    static bool ours, middle;
    if (!middle) {
        ours = c == '!';
        n = 0;
        middle = c != '\n';
        return ours;
    }
    middle = c != '\n';
    if (!ours)
        return false;
    if (c != '\n' && c != '\r' && n < sizeof line - 1)
        line[n++] = c;
    if (c == '\n') {
        line[n] = 0;
        run(line);
    }
    return true;
}
