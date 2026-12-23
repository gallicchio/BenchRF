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

/* RP2350 data sheet, table of GPIO functions: SPI by fours (RX, CSn, SCK, TX) in blocks of eight, I2C by twos (SDA, SCL) */
_Static_assert(PIN_FL_MISO % 4 == 0 && PIN_FL_SCK % 4 == 2 && PIN_FL_MOSI % 4 == 3, "the flash's pins have no SPI function there");
_Static_assert(PIN_FL_MISO / 8 % 2 == PIN_FL_SCK / 8 % 2 && PIN_FL_SCK / 8 % 2 == PIN_FL_MOSI / 8 % 2, "the flash's pins are of two SPIs");
_Static_assert(PIN_SDA % 2 == 0 && PIN_SCL % 2 == 1 && PIN_SDA / 2 % 2 == PIN_SCL / 2 % 2, "SDA and SCL are not of one I2C");
#define FLASH_SPI SPI_INSTANCE(PIN_FL_SCK / 8 % 2)
#define BUS I2C_INSTANCE(PIN_SDA / 2 % 2)

#define SPI_HZ 20000000             /* W25Q128JV: plain reads up to 50 MHz */
#define I2C_HZ 400000
#define I2C_PATIENCE_US 2000

/* ---- pins */

void hal_pin_out(unsigned pin, bool level)
{
    gpio_init(pin);                             /* an input, for as long as its level is not set */
    gpio_put(pin, level);
    gpio_set_dir(pin, GPIO_OUT);
}

void hal_pin_in(unsigned pin, int pull)
{
    gpio_init(pin);
    gpio_set_pulls(pin, pull == PULL_UP, pull == PULL_DOWN);
}

void hal_pin_off(unsigned pin)
{
    gpio_init(pin);
    gpio_set_pulls(pin, false, true);
    gpio_set_input_enabled(pin, false);         /* RP2350-E9: with its input on, a pad with only its pull-down sticks at 2 V */
}

void hal_put(unsigned pin, bool level) { gpio_put(pin, level); }
bool hal_get(unsigned pin) { return gpio_get(pin); }

_Static_assert(SYS_CLK_HZ <= 160000000, "hal_tick() counts cycles");
void hal_tick(void) { busy_wait_at_least_cycles(24); }     /* 150 ns at 160 MHz */

/* ---- time */

uint64_t hal_us(void) { return time_us_64(); }
void hal_delay_us(uint32_t us) { busy_wait_us(us); }

/* ---- I2C */

/* A part that was cut off in the middle of a byte holds SDA low: nine clocks let it finish. */
static void bus_free(void)
{
    gpio_init(PIN_SDA);
    gpio_init(PIN_SCL);
    gpio_pull_up(PIN_SDA);
    for (int i = 0; i < 9; i++) {
        gpio_set_dir(PIN_SCL, GPIO_OUT);        /* low, as gpio_init() left it */
        busy_wait_us(3);
        gpio_set_dir(PIN_SCL, GPIO_IN);         /* and up by the bus's own resistor */
        busy_wait_us(3);
    }
    gpio_set_function(PIN_SDA, GPIO_FUNC_I2C);
    gpio_set_function(PIN_SCL, GPIO_FUNC_I2C);
}

bool hal_i2c(uint8_t addr, const uint8_t *w, size_t nw, uint8_t *r, size_t nr)
{
    if (nw && i2c_write_timeout_us(BUS, addr, w, nw, nr > 0, I2C_PATIENCE_US) != (int)nw) {
        bus_free();
        return false;
    }
    if (nr && i2c_read_timeout_us(BUS, addr, r, nr, false, I2C_PATIENCE_US) != (int)nr) {
        bus_free();
        return false;
    }
    return true;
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

/* ---- the LEDs: WS2812B-2020 by a PIO program of four instructions, 50 ns a step.
 * A 0 is high for 6 steps (300 ns; 220 to 380) and low for 19 (950; 580 to 1000), a 1 is high for 13 (650; 580 to 1000) and low for 12
 * (600; 580 to 1000). Between two frames there are 20 ms (panel.c), and they want 280 us. */
enum { T1 = 6, T2 = 7, T3 = 12 };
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
    sm_config_set_clkdiv(&c, (float)clock_get_hz(clk_sys) / 20e6f);
    pio_gpio_init(pio0, PIN_LED_DAT);
    pio_sm_set_consecutive_pindirs(pio0, led_sm, PIN_LED_DAT, 1, true);
    pio_sm_init(pio0, led_sm, at, &c);
    pio_sm_set_enabled(pio0, led_sm, true);
}

void hal_leds(const uint32_t *grb, unsigned n)
{
    while (n--)
        pio_sm_put_blocking(pio0, led_sm, *grb++ << 8);
}

/* ---- the trigger input */

static volatile uint32_t edges;
static void on_edge(uint gpio, uint32_t events)
{
    (void)gpio;
    (void)events;
    edges = edges + 1;
}
uint32_t hal_trigger_edges(void) { return edges; }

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

void hal_write(const char *s, size_t n)
{
    uint64_t last = time_us_64();
    while (n && tud_mounted()) {
        uint32_t k = tud_cdc_write(s, n);
        s += k;
        n -= k;
        if (k)
            last = time_us_64();
        else if (time_us_64() - last > 2000000)
            return;                             /* the host has stopped reading */
        tud_cdc_write_flush();
        if (n)
            board_poll();
    }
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
    spi_init(FLASH_SPI, SPI_HZ);                /* mode 0 */
    gpio_set_function(PIN_FL_SCK, GPIO_FUNC_SPI);
    gpio_set_function(PIN_FL_MOSI, GPIO_FUNC_SPI);
    gpio_set_function(PIN_FL_MISO, GPIO_FUNC_SPI);
    gpio_pull_up(PIN_FL_MISO);                  /* without a flash it reads 0xff and not noise */
    i2c_init(BUS, I2C_HZ);
    gpio_set_function(PIN_SDA, GPIO_FUNC_I2C);
    gpio_set_function(PIN_SCL, GPIO_FUNC_I2C);
    leds_init();
    gpio_init(PIN_TRIG_IN);
    gpio_set_irq_enabled_with_callback(PIN_TRIG_IN, GPIO_IRQ_EDGE_RISE, true, on_edge);
}
