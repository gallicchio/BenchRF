/* hal_target.h: what main.c needs of hal_rp2350.c beyond hal.h. */
#pragma once
#include <stdbool.h>
#define HAL_WATCHDOG_MS 2000
void hal_init(void);
void hal_watch(void);               /* from here on hal_poll() has to come round within HAL_WATCHDOG_MS */
bool hal_reboot_asked(void);        /* over USB, by the reset interface */
