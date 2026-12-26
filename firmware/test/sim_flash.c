#include "sim_flash.h"
#include <string.h>

sim_flash flash_chip;

#ifdef BENCHRF_BARE                     /* on the chip itself there is no room for 16 MB */
#include "../bare/bare.h"
#define cell bare_cell
#define look bare_look
#define forget bare_forget
#else
static uint8_t *cell(uint32_t at) { return &flash_chip.mem[at]; }
static uint8_t look(uint32_t at) { return flash_chip.mem[at]; }
static void forget(uint32_t at) { memset(&flash_chip.mem[at], 0xff, 4096); }
#endif

static uint8_t cmd, buf[256], wel, reset_enabled;
static uint32_t addr, n;
static bool selected, wrapped;
static uint64_t busy_until;

static unsigned chance(void)
{
    flash_chip.seed = flash_chip.seed * 1103515245u + 12345u;
    return flash_chip.seed >> 16;
}

static bool dying(void) { return flash_chip.die_after && --flash_chip.die_after == 0; }

void sim_flash_select(bool low)
{
    sim_flash *c = &flash_chip;
    if (low == selected)
        return;
    selected = low;
    if (low) {
        n = 0;
        wrapped = false;
        return;
    }
    if (!n || c->absent)
        return;
    bool busy = c->now_us() < busy_until;
    if (busy && cmd != 0x05) {
        c->breaches++;
        return;
    }
    if (cmd == 0x06) {
        wel = 1;
    } else if (cmd == 0x02 && n > 4) {
        uint32_t count = n - 4 > 256 ? 256 : n - 4, page = addr & ~255u;
        if (!wel || wrapped) {
            c->breaches++;
            if (!wel)
                return;
        }
        bool die = dying();
        uint32_t whole = die ? chance() % (count + 1) : count;
        if (die && chance() % 4 == 0)
            c->die();                                           /* before anything has changed */
        for (uint32_t k = 0; k < count; k++) {
            uint8_t *m = cell(page | ((addr + k) & 255)), want = buf[k];
            if (want & ~*m)
                c->breaches++;
            *m &= k < whole ? want : (uint8_t)(want | chance());
        }
        if (die)
            c->die();
        c->programs++;
        wel = 0;
        busy_until = c->now_us() + 700;
    } else if (cmd == 0x20 && n == 4) {
        if (!wel) {
            c->breaches++;
            return;
        }
        if (dying()) {
            uint8_t *m = cell(addr & ~4095u);
            unsigned kind = chance() % 4;                       /* hardly begun, half way, nearly done, not begun */
            if (kind == 3)
                c->die();
            for (int k = 0; k < 4096; k++)
                m[k] |= (uint8_t)(kind == 0 ? chance() & chance() & chance() : kind == 1 ? chance() : chance() | chance() | chance());
            c->die();
        }
        forget(addr & ~4095u);
        c->erases++;
        wel = 0;
        busy_until = c->now_us() + 60000;
    } else if (cmd == 0x66) {
        reset_enabled = 1;
        return;
    } else if (cmd == 0x99 && reset_enabled) {
        wel = 0;
    }
    reset_enabled = 0;
}

uint8_t sim_flash_byte(uint8_t in)
{
    sim_flash *c = &flash_chip;
    uint32_t k = n++;
    if (!selected || c->absent)
        return 0xff;
    if (k == 0) {
        cmd = in;
        addr = 0;
        return 0xff;
    }
    bool busy = c->now_us() < busy_until;
    switch (cmd) {
    case 0x9f:
        return busy ? 0xff : k == 1 ? 0xef : k == 2 ? 0x40 : 0x18;
    case 0x05:
        return (uint8_t)(busy | wel << 1);
    case 0x03:
        if (k <= 3) {
            addr = addr << 8 | in;
            return 0xff;
        }
        return busy ? 0xff : look(addr++ % SIM_FLASH_SIZE);
    case 0x02:
    case 0x20:
        if (k <= 3)
            addr = addr << 8 | in;
        else {
            if ((addr & 255) + k - 4 > 255)
                wrapped = true;
            buf[(k - 4) % 256] = in;
        }
        return 0xff;
    }
    return 0xff;
}
