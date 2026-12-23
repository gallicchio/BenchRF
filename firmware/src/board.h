/* board.h: the whole board: started once, then board_task() for ever. */
#pragma once
#include <stdbool.h>
#include <stdint.h>

void board_init(void);
void board_task(void);              /* one turn of everything that goes on by itself: lists, buttons, LEDs, temperature, meter */
void board_poll(void);              /* what must go on during a wait too: the host, the watchdog, the meter's limit and the source's lock */
void board_wait_us(uint32_t us);    /* a wait of more than a millisecond or so */
void board_reset(void);             /* *RST: nothing connected, everything off, every setting as at power-up */
void board_park(void);              /* the same, and the switches left to their resistors: before the controller goes away */
