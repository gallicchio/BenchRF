/* panel.h: the LED beside every jack and the two buttons. */
#pragma once
#include <stdbool.h>

enum { LED_ON, LED_OFF, LED_DIM, N_LED_MODE };
extern int led_mode;
extern bool led_blank;          /* dark while anything is connected, so that a measurement is not disturbed */

void panel_init(void);
void panel_reset(void);
void panel_task(void);
