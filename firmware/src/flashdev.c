#include "flashdev.h"
#include <string.h>
#include "board.h"
#include "board_pins.h"
#include "hal.h"

static void command(const uint8_t *cmd, size_t n, const uint8_t *out, uint8_t *in, size_t m)
{
    hal_put(PIN_FL_CS_N, false);
    hal_spi(cmd, NULL, n);
    if (m)
        hal_spi(out, in, m);
    hal_put(PIN_FL_CS_N, true);
    hal_tick();
}

static uint8_t status(void)
{
    uint8_t c = 0x05, s = 0xff;
    command(&c, 1, NULL, &s, 1);
    return s;
}

/* W25Q128JV: a page in 3 ms at the most, a sector in 400 ms. The wait goes on serving the host and the meter's limit. */
static bool wait_done(uint32_t most_ms)
{
    uint64_t end = hal_us() + (uint64_t)most_ms * 1000;
    while (status() & 1) {
        if (hal_us() > end)
            return false;
        board_wait_us(100);
    }
    return true;
}

bool flash_probe(void)
{
    static const uint8_t enable = 0x66, reset = 0x99, id = 0x9f;
    uint8_t r[3];
    hal_pin_out(PIN_FL_CS_N, true);
    command(&enable, 1, NULL, NULL, 0);
    command(&reset, 1, NULL, NULL, 0);
    hal_delay_us(50);                               /* 30 us, during which it hears nothing */
    command(&id, 1, NULL, r, 3);
    return r[0] == 0xef && r[2] == 0x18;            /* Winbond, 128 Mbit; the middle byte tells the -JV's variants apart */
}

void flash_read(uint32_t at, void *to, size_t n)
{
    uint8_t c[4] = {0x03, (uint8_t)(at >> 16), (uint8_t)(at >> 8), (uint8_t)at};
    command(c, 4, NULL, to, n);
}

static bool write_enable(void)
{
    static const uint8_t c = 0x06;
    command(&c, 1, NULL, NULL, 0);
    return (status() & 3) == 2;
}

bool flash_program(uint32_t at, const void *from, size_t n)
{
    const uint8_t *p = from;
    uint8_t back[FLASH_PAGE];
    while (n) {
        size_t k = FLASH_PAGE - at % FLASH_PAGE;    /* a page's address wraps: never over its end */
        k = k < n ? k : n;
        uint8_t c[4] = {0x02, (uint8_t)(at >> 16), (uint8_t)(at >> 8), (uint8_t)at};
        if (!write_enable())
            return false;
        command(c, 4, p, NULL, k);
        if (!wait_done(10))
            return false;
        flash_read(at, back, k);
        if (memcmp(back, p, k))
            return false;
        at += (uint32_t)k;
        p += k;
        n -= k;
    }
    return true;
}

bool flash_erase(uint32_t at)
{
    uint8_t c[4] = {0x20, (uint8_t)(at >> 16), (uint8_t)(at >> 8), (uint8_t)at};
    uint8_t back[FLASH_PAGE];
    if (!write_enable())
        return false;
    command(c, 4, NULL, NULL, 0);
    if (!wait_done(1000))
        return false;
    for (uint32_t k = 0; k < FLASH_SECTOR; k += FLASH_PAGE) {
        flash_read(at + k, back, FLASH_PAGE);
        for (unsigned i = 0; i < FLASH_PAGE; i++)
            if (back[i] != 0xff)
                return false;
    }
    return true;
}
