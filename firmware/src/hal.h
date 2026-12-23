/* hal.h: everything the firmware asks of the hardware. hal_rp2350.c does it on the board, test/sim_board.c on a PC;
 * nothing else in src/ knows which. It is kept this small because what is below it is what no simulator runs. */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

enum { PULL_NONE, PULL_UP, PULL_DOWN };

void hal_pin_out(unsigned pin, bool level);     /* make it an output that starts at this level, with no glitch */
void hal_pin_in(unsigned pin, int pull);
void hal_pin_off(unsigned pin);                 /* no output, no input buffer, pulled down: for a pin of an unpowered chip */
void hal_put(unsigned pin, bool level);
bool hal_get(unsigned pin);
void hal_tick(void);                            /* 150 ns or more: half a clock of the shift registers and the serial parts */

bool hal_i2c(uint8_t addr, const uint8_t *w, size_t nw, uint8_t *r, size_t nr);   /* write, then read after a repeated start */
void hal_spi(const uint8_t *out, uint8_t *in, size_t n);     /* the calibration flash; in may be NULL */
void hal_leds(const uint32_t *grb, unsigned n);              /* 0x00GGRRBB each */

uint64_t hal_us(void);
void hal_delay_us(uint32_t us);                 /* wait, serving nothing */
void hal_poll(void);                            /* inside every long wait: USB and the watchdog */
uint32_t hal_trigger_edges(void);               /* rising edges of the trigger input since the start */

void hal_write(const char *s, size_t n);        /* to the host; waits while the host is slow, gives up when it is gone */
const char *hal_serial(void);
void hal_bootloader(void);                      /* does not return */
