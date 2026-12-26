/* hal_rp2350.c: hal.h on the RP2354A. No simulator runs this file, main.c and usb_descriptors.c: what is in them is proved on the
 * first board (firmware/README.md lists it).
 *
 * The shift registers, the attenuators and the synthesizer are clocked by plain output pins, so any GPIO will do for them. The flash and
 * the I2C bus use the chip's own peripherals, which reach only certain pins: the instance follows from the pin, and the
 * assertions below stop the build if a pin moves to where its function is not. */
#include "hal.h"
#include <string.h>
#include "board.h"
#include "board_pins.h"
#include "hal_target.h"
#include "hardware/clocks.h"
#include "hardware/gpio.h"
#include "hardware/i2c.h"
#include "hardware/pio.h"
#include "hardware/spi.h"
#include "hardware/watchdog.h"
#include "pico/bootrom.h"
#include "pico/stdlib.h"
#include "pico/unique_id.h"
#include "tusb.h"
#ifdef BENCHRF_BARE                 /* a test build that touches no pin: firmware/bare/bare.c. What reaches one is left out here, */
#include "bare.h"                   /* and the simulator's board answers in its place */
#endif

/* The SDK's reset interface lets the host name a GPIO that is to blink during an update. No pin of this board is free for that: 25 would pulse
 * TRIG OUT and 17 turn the switches' drivers on. (CMakeLists.txt sets it for every file.) */
#if !PICO_STDIO_USB_RESET_BOOTSEL_FIXED_ACTIVITY_LED || defined(PICO_STDIO_USB_RESET_BOOTSEL_ACTIVITY_LED)
#error "the host could have the bootloader blink any pin"
#endif

/* RP2350 data sheet, table of GPIO functions: SPI by fours (RX, CSn, SCK, TX) in blocks of eight, I2C by twos (SDA, SCL) */
_Static_assert(PIN_FL_MISO % 4 == 0 && PIN_FL_SCK % 4 == 2 && PIN_FL_MOSI % 4 == 3, "the flash's pins have no SPI function there");
_Static_assert(PIN_FL_MISO / 8 % 2 == PIN_FL_SCK / 8 % 2 && PIN_FL_SCK / 8 % 2 == PIN_FL_MOSI / 8 % 2, "the flash's pins are of two SPIs");
_Static_assert(PIN_SDA % 2 == 0 && PIN_SCL % 2 == 1 && PIN_SDA / 2 % 2 == PIN_SCL / 2 % 2, "SDA and SCL are not of one I2C");
#define FLASH_SPI SPI_INSTANCE(PIN_FL_SCK / 8 % 2)
#define BUS I2C_INSTANCE(PIN_SDA / 2 % 2)

#define SPI_HZ 20000000             /* W25Q128JV: plain reads up to 50 MHz */
#define I2C_HZ 400000
#define I2C_PATIENCE_US 2000
#define I2C_STOP_US 50              /* est: what is left of a byte, 23 us at the most, and the STOP, twice over */

/* ---- pins */
#ifndef BENCHRF_BARE

void hal_pin_out(unsigned pin, bool level)
{
    gpio_init(pin);                             /* an input, for as long as its level is not set */
    gpio_put(pin, level);
    gpio_set_dir(pin, GPIO_OUT);
}

/* RP2350-E9 (data sheet, appendix D.5.1; mended in stepping A3): with its input on, a pad that comes between low and high feeds itself some 120 uA and stays at
 * 2.2 V against its pull-down. The remedy given there: a pin with a pull-down has its input on only while it is read */
static uint32_t while_read;

void hal_pin_in(unsigned pin, int pull)
{
    gpio_init(pin);
    gpio_set_pulls(pin, pull == PULL_UP, pull == PULL_DOWN);
    while_read &= ~(1u << pin);
    if (pull == PULL_DOWN) {
        while_read |= 1u << pin;
        gpio_set_input_enabled(pin, false);
    }
}

void hal_pin_off(unsigned pin)
{
    gpio_init(pin);
    gpio_set_pulls(pin, false, true);
    gpio_set_input_enabled(pin, false);         /* RP2350-E9, as above */
    while_read &= ~(1u << pin);
}

void hal_put(unsigned pin, bool level) { gpio_put(pin, level); }
bool hal_get(unsigned pin)
{
    if (!(while_read >> pin & 1))
        return gpio_get(pin);
    hw_set_bits(&pads_bank0_hw->io[pin], PADS_BANK0_GPIO0_IE_BITS);     /* and not by a call: this is done for every bit of the shift registers */
    busy_wait_at_least_cycles(8);               /* the pad, and the two stages that bring it to the clock */
    bool level = gpio_get(pin);
    hw_clear_bits(&pads_bank0_hw->io[pin], PADS_BANK0_GPIO0_IE_BITS);
    return level;
}
#endif

#define TICK_CYCLES 24              /* 160 ns at 150 MHz */
_Static_assert(TICK_CYCLES * 1000ll >= HAL_TICK_NS * (SYS_CLK_HZ / 1000000ll), "hal_tick() counts cycles");
void hal_tick(void) { busy_wait_at_least_cycles(TICK_CYCLES); }

/* ---- time */

uint64_t hal_us(void) { return time_us_64(); }
void hal_delay_us(uint32_t us) { busy_wait_us(us); }

/* ---- I2C */
#ifndef BENCHRF_BARE

static void bus_pins(void)
{
    gpio_set_function(PIN_SDA, GPIO_FUNC_I2C);
    gpio_set_function(PIN_SCL, GPIO_FUNC_I2C);
}

/* Let go or pulled low, and never driven high: the bus has its own resistors, to 3V3_RF */
static void bus_low(unsigned pin, bool low)
{
    gpio_set_dir(pin, low ? GPIO_OUT : GPIO_IN);    /* low, as gpio_init() left it */
    busy_wait_us(3);
}

/* A part that was cut off while it was sending holds SDA low: clocks let it finish, nine at the most, and none that it does not need: one that was being
 * written to would take them for ones. Then a START and a STOP, which end whatever a part believes itself to be in. While 3V3_RF is missing both lines are
 * low, and there is nobody to free. */
static void bus_free(void)
{
    gpio_init(PIN_SDA);
    gpio_init(PIN_SCL);
    gpio_disable_pulls(PIN_SDA);                /* the bus has its own resistors to 3V3_RF. A pad wakes up with its pull-down on, which */
    gpio_disable_pulls(PIN_SCL);                /* slows every rise, and a pull-up would feed the RF side from this one's supply */
    busy_wait_us(3);
    if (gpio_get(PIN_SCL)) {
        for (int i = 0; i < 9 && !gpio_get(PIN_SDA); i++) {
            bus_low(PIN_SCL, true);
            bus_low(PIN_SCL, false);
        }
        bus_low(PIN_SDA, true);
        bus_low(PIN_SDA, false);
    }
    bus_pins();
}

/* The block stays in reset until its pins are its own again. An input that no pin feeds is low for it (data sheet 9.4): taking SDA away is a START to a block that
 * runs, no STOP follows, and it takes the bus for busy until its next reset. (Measured on a real RP2354A by BenchPower's session, 2026-12-25; the emulator shows it) */
static void bus_afresh(void)
{
    i2c_deinit(BUS);
    bus_free();
    i2c_init(BUS, I2C_HZ);
}

bool hal_i2c(uint8_t addr, const uint8_t *w, size_t nw, uint8_t *r, size_t nr)
{
    const int wrote = nw ? i2c_write_timeout_us(BUS, addr, w, nw, nr > 0, I2C_PATIENCE_US) : 0;
    const int got = nr && wrote == (int)nw ? i2c_read_timeout_us(BUS, addr, r, nr, false, I2C_PATIENCE_US) : 0;
    if (wrote == (int)nw && got == (int)nr)
        return true;
    /* The block ends by itself, with a STOP, what nobody acknowledges, and the SDK does not always wait for that */
    for (uint64_t end = time_us_64() + I2C_STOP_US; BUS->hw->status & I2C_IC_STATUS_MST_ACTIVITY_BITS && time_us_64() < end;)
        tight_loop_contents();
    busy_wait_us(2);                            /* the bus stays free for 1.3 us */
    /* Still in the middle of it, or a line is held: from the beginning. And after every transfer that ran out of time: a block that has seen a START and no STOP
     * waits with both lines high and no activity, and only its reset ends that */
    if (wrote == PICO_ERROR_TIMEOUT || got == PICO_ERROR_TIMEOUT || BUS->hw->status & I2C_IC_STATUS_MST_ACTIVITY_BITS || !gpio_get(PIN_SDA) || !gpio_get(PIN_SCL))
        bus_afresh();
    return false;
}

/* ---- the calibration flash */

void hal_spi(const uint8_t *out, uint8_t *in, size_t n)
{
    if (!in)
        spi_write_blocking(FLASH_SPI, out, n);
    else if (!out)
        spi_read_blocking(FLASH_SPI, 0, in, n);
    else
        spi_write_read_blocking(FLASH_SPI, out, in, n);
}
#endif

/* ---- the LEDs: WS2812B-2020 by a PIO program of four instructions, 50.8 ns a step: 7 5/8 of the system's clocks.
 * A 0 is high for 6 steps (220 to 380 ns by the data sheet, V6 p. 5) and low for 19 (580 to 1000), a 1 is high for 13 and low for 12 (both 580 to
 * 1000), and a bit takes 1.25 us at the least. A divider with a fraction makes some steps a clock shorter: the assertions count with that.
 * Between two frames there are 20 ms (panel.c), and they want 280 us. */
enum { T1 = 6, T2 = 7, T3 = 12, LED_DIV = 7 * 256 + 160 };
#define CLOCKS(steps) ((steps) * LED_DIV / 256)                             /* or one more */
#define LED_FITS(steps, least_ns, most_ns) (CLOCKS(steps) * 1000ll >= (least_ns) * (SYS_CLK_HZ / 1000000ll) \
                                            && (CLOCKS(steps) + 1) * 1000ll <= (most_ns) * (SYS_CLK_HZ / 1000000ll))
_Static_assert(LED_FITS(T1, 220, 380) && LED_FITS(T2 + T3, 580, 1000) && LED_FITS(T1 + T2, 580, 1000) && LED_FITS(T3, 580, 1000), "an LED's pulse");
_Static_assert(LED_FITS(T1 + T2 + T3, 1250, 1300), "an LED's bit");
static uint led_sm;

static void leds_init(void)
{
    static uint16_t code[4];
    const uint side = 1;
    code[0] = (uint16_t)(pio_encode_out(pio_x, 1) | pio_encode_sideset(side, 0) | pio_encode_delay(T3 - 1));
    code[1] = (uint16_t)(pio_encode_jmp_not_x(3) | pio_encode_sideset(side, 1) | pio_encode_delay(T1 - 1));
    code[2] = (uint16_t)(pio_encode_jmp(0) | pio_encode_sideset(side, 1) | pio_encode_delay(T2 - 1));
    code[3] = (uint16_t)(pio_encode_nop() | pio_encode_sideset(side, 0) | pio_encode_delay(T2 - 1));
    static const struct pio_program program = {.instructions = code, .length = 4, .origin = -1};
    uint at = pio_add_program(pio0, &program);
    led_sm = pio_claim_unused_sm(pio0, true);
    pio_sm_config c = pio_get_default_sm_config();
    sm_config_set_wrap(&c, at, at + 3);
    sm_config_set_sideset(&c, side, false, false);
    sm_config_set_sideset_pins(&c, PIN_LED_DAT);
    sm_config_set_out_shift(&c, false, true, 24);
    sm_config_set_fifo_join(&c, PIO_FIFO_JOIN_TX);
    sm_config_set_clkdiv_int_frac8(&c, LED_DIV / 256, LED_DIV % 256);
#ifndef BENCHRF_BARE
    pio_gpio_init(pio0, PIN_LED_DAT);
#endif
    pio_sm_set_consecutive_pindirs(pio0, led_sm, PIN_LED_DAT, 1, true);
    pio_sm_init(pio0, led_sm, at, &c);
    pio_sm_set_enabled(pio0, led_sm, true);
}

#ifdef BENCHRF_BARE
volatile uint32_t *hal_leds_unseen(void)
{
    static bool once;
    if (!once)
        leds_init();
    once = true;
    return &pio0_hw->txf[led_sm];
}
#else
void hal_leds(const uint32_t *grb, unsigned n)
{
    while (n--)
        pio_sm_put_blocking(pio0, led_sm, *grb++ << 8);
}

/* ---- the trigger input */

/* A trigger is an edge now and then. A signal at the jack (a 10 MHz reference in the wrong socket) is an edge every 100 ns, and its
 * interrupts would leave the main loop no time at all: after TRIG_BURST edges that nobody has asked about, the input is deaf until
 * somebody asks. Whoever counts missed triggers gets at least that many. */
#define TRIG_BURST 64
static volatile uint32_t edges, unseen;
static volatile bool deaf;
static void on_edge(uint gpio, uint32_t events)
{
    (void)gpio;
    (void)events;
    edges = edges + 1;
    unseen = unseen + 1;
    if (unseen >= TRIG_BURST) {
        deaf = true;
        gpio_set_irq_enabled(PIN_TRIG_IN, GPIO_IRQ_EDGE_RISE, false);
    }
}
uint32_t hal_trigger_edges(void)
{
    uint32_t n = edges;
    unseen = 0;
    if (deaf) {
        deaf = false;
        gpio_set_irq_enabled(PIN_TRIG_IN, GPIO_IRQ_EDGE_RISE, true);    /* which forgets the edges that came meanwhile */
    }
    return n;
}
#endif

/* ---- the host */

static bool watching, reboot_asked;

void hal_watch(void)
{
    watchdog_enable(HAL_WATCHDOG_MS, true);
    watching = true;
}

bool hal_reboot_asked(void) { return reboot_asked; }

void hal_poll(void)
{
#ifdef BENCHRF_BARE
    bare_poll();
#endif
    static bool inside;
    if (!inside) {                              /* TinyUSB's task is not to be entered twice */
        inside = true;
        tud_task();
        inside = false;
    }
    if (!watching)
        return;
    /* The reset interface asks for "reboot into the program" by loading the watchdog with 100 ms, which the next feed would undo:
     * a load that small is somebody else's, and becomes a reboot from the main loop */
    if ((watchdog_hw->ctrl & WATCHDOG_CTRL_TIME_BITS) <= 100000) {
        reboot_asked = true;
        watchdog_enable(HAL_WATCHDOG_MS, true);
    }
    watchdog_update();
}

/* Never more than there is room for: while the host has not raised DTR, TinyUSB writes over what is still waiting in its buffer */
bool hal_write(const char *s, size_t n)
{
    uint64_t last = time_us_64();
    while (n) {
        uint32_t room = tud_cdc_write_available(), k = n < room ? n : room;
        if (!tud_mounted() || time_us_64() - last > HAL_PATIENCE_MS * 1000)
            return false;
        if (k) {
            k = tud_cdc_write(s, k);
            s += k;
            n -= k;
            last = time_us_64();
        }
        tud_cdc_write_flush();
        if (n)
            board_poll();
    }
    return true;
}

const char *hal_serial(void)
{
    static char id[2 * PICO_UNIQUE_BOARD_ID_SIZE_BYTES + 1];
    if (!*id)
        pico_get_unique_board_id_string(id, sizeof id);
    return id;
}

void hal_bootloader(void)
{
    rom_reset_usb_boot_extra(-1, 0, false);
    for (;;)
        tight_loop_contents();
}

/* ---- */

void hal_init(void)
{
#ifdef BENCHRF_BARE
    bare_start();
#else
    spi_init(FLASH_SPI, SPI_HZ);                /* mode 0 */
    gpio_set_function(PIN_FL_SCK, GPIO_FUNC_SPI);
    gpio_set_function(PIN_FL_MOSI, GPIO_FUNC_SPI);
    gpio_set_function(PIN_FL_MISO, GPIO_FUNC_SPI);
    gpio_pull_up(PIN_FL_MISO);                  /* without a flash it reads 0xff and not noise */
    bus_afresh();                               /* a reset may have come in the middle of a byte */
    leds_init();
    gpio_init(PIN_TRIG_IN);
    gpio_set_irq_enabled_with_callback(PIN_TRIG_IN, GPIO_IRQ_EDGE_RISE, true, on_edge);
#endif
}
