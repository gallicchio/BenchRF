/* bare.h: the test build for a strange RP2350 board (bare.c). Only seen with BENCHRF_BARE. */
#pragma once
#include <stdbool.h>
#include <stdint.h>

void bare_start(void);                  /* in hal_init()'s place */
void bare_poll(void);                   /* from hal_poll(): the longest gap, and the way home when the time is up */
bool bare_char(char c);                 /* a character from the host; true: it belongs to a line that begins with '!' and is dealt with */
uint64_t bare_ns(void);                 /* the board model's clock */
uint8_t *bare_cell(uint32_t at);        /* a byte of the model's flash, to be written */
uint8_t bare_look(uint32_t at);         /* the same, to be read */
void bare_forget(uint32_t sector_at);   /* erased */

/* hal_rp2350.c: the LEDs' program, running in the PIO with no pin given to it */
volatile uint32_t *hal_leds_unseen(void);   /* where its bits go in, 24 at the top of a word, eight words at the most */
