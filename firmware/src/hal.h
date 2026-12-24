/* hal.h: everything the firmware asks of the hardware. hal_rp2350.c does it on the board, test/sim_board.c on a PC;
 * nothing else in src/ knows which. It is kept this small because what is below it is what no simulator runs. */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

enum { PULL_NONE, PULL_UP, PULL_DOWN };

void hal_pin_out(unsigned pin, bool level);     /* make it an output that starts at this level, with no glitch */
void hal_pin_in(unsigned pin, int pull);         /* with PULL_DOWN its input buffer is on only while hal_get() reads it: RP2350-E9 */
void hal_pin_off(unsigned pin);                 /* no output, no input buffer, pulled down: for a pin of an unpowered chip */
void hal_put(unsigned pin, bool level);
bool hal_get(unsigned pin);
/* Half a clock of the shift registers and the serial parts. NEVER UNDER 100 ns: behind their 330 ohm, 300 mm and 13 inputs the clock and the data come after 20
 * to 30 ns and take up to 37 to pass the undefined band (sim/spice/NOTES.md, c), and the 74HC595 itself wants 95 at a low supply */
#define HAL_TICK_NS 150
_Static_assert(HAL_TICK_NS >= 100, "too fast for the shift registers' lines");
void hal_tick(void);                            /* that long or longer */

bool hal_i2c(uint8_t addr, const uint8_t *w, size_t nw, uint8_t *r, size_t nr);   /* write, then read after a repeated start */
void hal_spi(const uint8_t *out, uint8_t *in, size_t n);     /* the calibration flash; in may be NULL */
void hal_leds(const uint32_t *grb, unsigned n);              /* 0x00GGRRBB each */

uint64_t hal_us(void);
void hal_delay_us(uint32_t us);                 /* wait, serving nothing */
void hal_poll(void);                            /* inside every long wait: USB and the watchdog */
uint32_t hal_trigger_edges(void);               /* rising edges of the trigger input since the start */

/* To the host. Waits while the host is slow, serving everything else; false when it has taken nothing for HAL_PATIENCE_MS or is gone: the rest is
 * lost, and more of the same reply would only be a hole in it */
#define HAL_PATIENCE_MS 2000
bool hal_write(const char *s, size_t n);
const char *hal_serial(void);
void hal_bootloader(void);                      /* does not return */
