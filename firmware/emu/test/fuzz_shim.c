/* fuzz_shim.c: cpu.c alone, for fuzz.py. Whatever is not memory is an address outside. */
#include <stdarg.h>
#include <stdlib.h>
#include "../cpu.c"
u64 now;
u8 *rom, *sram, *flash;
u32 sio_out, sio_oe;
char stop_why[512];
int outside;
u32 sio_in(void) { return 0; }
void gpio_out_op(int what, u64 mask, u64 value) { (void)what; (void)mask; (void)value; }
u32 io_read(u32 a, int size) { (void)a; (void)size; outside = 1; return 0; }
void io_write(u32 a, u32 v, int size) { (void)a; (void)v; (void)size; outside = 1; }
void event_at(event *e, u64 at, void (*fn)(void *), void *arg) { (void)e; (void)at; (void)fn; (void)arg; }
void event_off(event *e) { (void)e; }
u64 event_next(void) { return NEVER; }
void events_run(void) {}
void stop(const char *fmt, ...) { va_list ap; va_start(ap, fmt); vsnprintf(stop_why, sizeof stop_why, fmt, ap); va_end(ap); }
void finding(const char *kind, const char *fmt, ...) { (void)kind; (void)fmt; }

void shim_init(void)
{
    rom = calloc(1, ROM_SIZE); sram = calloc(1, SRAM_SIZE); flash = calloc(1, FLASH_SIZE);
    memset(&cpu, 0, sizeof cpu);
    cpu.secure = true;
    cpu.cpacr = 0xffffffff;
}
u8 *shim_mem(int which) { return which ? flash : sram; }
/* regs: r0-r15, xpsr, fpscr, s0-s31 */
int shim_step(u32 *g)
{
    memcpy(cpu.r, g, 64);
    set_flags(g[16]); cpu.ge = g[16] >> 16 & 15; cpu.it = (g[16] >> 25 & 3) | (g[16] >> 10 & 63) << 2;
    cpu.fpscr = g[17];
    memcpy(cpu.s, g + 18, 128);
    cpu.control[1] = 0;
    outside = 0; *stop_why = 0;
    emu_step();
    memcpy(g, cpu.r, 64);
    g[16] = xpsr(); g[17] = cpu.fpscr;
    memcpy(g + 18, cpu.s, 128);
    return *stop_why ? 2 : outside;
}
