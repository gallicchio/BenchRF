/* benchrf.h: the Pico SDK's description of BenchRF: an RP2354A, the QFN-60 RP2350 with 2 MB of flash in the package. */
#ifndef _BOARDS_BENCHRF_H
#define _BOARDS_BENCHRF_H

#define BENCHRF_REV_A
#define PICO_RP2350A 1                       /* the QFN-60 package: GPIO 0-29 */

/* 12 MHz crystal, given time to start */
#define PICO_XOSC_STARTUP_DELAY_MULTIPLIER 64

/* the flash stacked in the package */
#define PICO_BOOT_STAGE2_CHOOSE_W25Q080 1
#define PICO_FLASH_SPI_CLKDIV 2
#define PICO_FLASH_SIZE_BYTES (2 * 1024 * 1024)

#define PICO_RP2350_A2_SUPPORTED 1
#endif
