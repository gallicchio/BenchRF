/* main.c: BenchRF's firmware on the board. Everything it does is in board.c and below; this is the start, the loop, and what happens
 * when something hangs: the watchdog starts the board again (every reset leaves the switches to their resistors: all ports terminated,
 * and the source without its supply), and after three times in a row the bootloader takes over, so that a bad image can be
 * replaced over USB with nobody opening the box. */
#include "board.h"
#include "commands.h"
#include "hal.h"
#include "hal_target.h"
#include "hardware/watchdog.h"
#include "pico/stdlib.h"
#include "tusb.h"
#ifdef BENCHRF_BARE
#include "bare.h"
#endif

#define HANGS_TO_BOOTLOADER 3       /* counted in watchdog scratch register 0, which a power cycle clears */

int main(void)
{
    if (watchdog_enable_caused_reboot()) {      /* only a timeout, not a reboot that was asked for */
        if (++watchdog_hw->scratch[0] >= HANGS_TO_BOOTLOADER) {
            watchdog_hw->scratch[0] = 0;
            hal_bootloader();
        }
    } else {
        watchdog_hw->scratch[0] = 0;
    }
    hal_watch();                                /* first: whatever hangs after this is caught */
    hal_init();
    board_init();
    tusb_init();
    uint64_t start = hal_us();
    for (;;) {
        board_task();
        for (char c = 0; c != '\n' && tud_cdc_available();) {      /* a line at a time: the rest has its turn between them */
            c = (char)tud_cdc_read_char();
#ifdef BENCHRF_BARE
            if (bare_char(c))
                continue;
#endif
            commands_char(c);
        }
        if (hal_reboot_asked()) {
            board_park();
            watchdog_reboot(0, 0, 10);
            for (;;)
                tight_loop_contents();
        }
        if (watchdog_hw->scratch[0] && hal_us() - start > 60000000)
            watchdog_hw->scratch[0] = 0;        /* a minute without a hang: the count starts again */
    }
}
