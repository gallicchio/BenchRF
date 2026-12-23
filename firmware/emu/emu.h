/* emu.h: what the parts of the emulator share. cpu.c is the Cortex-M33, chip.c the rest of the RP2354A, usb.c its USB controller and the
 * host at the other end, board.c the nets and the parts on them, rf.c the way of a signal through the switches.
 * Time is counted in twelfths of a nanosecond (TICKS a second): 12 MHz, 48 MHz and 150 MHz all come out even. */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

typedef uint8_t u8; typedef uint16_t u16; typedef uint32_t u32; typedef uint64_t u64; typedef int32_t s32; typedef int64_t s64;
#define TICKS 12000000000ull
#define NS(n) ((u64)(n) * 12)
#define US(n) ((u64)(n) * 12000)
#define MS(n) ((u64)(n) * 12000000)
#define NEVER UINT64_MAX

extern u64 now;

/* ---- events: a slot has one time at which its function is called, or NEVER */
typedef struct event { u64 at; void (*fn)(void *arg); void *arg; int heap; } event;
void event_at(event *e, u64 at, void (*fn)(void *), void *arg);
void event_off(event *e);
u64 event_next(void);
void events_run(void);
void events_clear(void);

/* ---- findings: what the emulator has seen that no board should do. The same one is counted, not repeated */
void finding(const char *kind, const char *fmt, ...) __attribute__((format(printf, 2, 3)));
void stop(const char *fmt, ...) __attribute__((format(printf, 1, 2)));      /* the emulation cannot go on */
extern char stop_why[512];

/* ---- cpu.c */
typedef struct {
    u32 r[16];                      /* r[13] is the stack pointer in use */
    u32 n, z, c, v, q, ge, it, ipsr;
    u32 sp[2][2];                   /* [secure][process]: the ones not in use */
    u32 splim[2][2], control[2], primask[2], basepri[2], faultmask[2];
    u32 s[32], fpscr;
    bool secure, handler, asleep, event_flag, exclusive;
    u32 exclusive_at;
    u64 cycles, instructions;
    /* PPB */
    u32 vtor[2], cpacr, nsacr, ccr, aircr, shcsr, fpccr, fpdscr, syst_csr, syst_rvr;
    u64 syst_from;
    bool pend_sv, pend_st, pend_nmi, pend_svc;
    u8 pri[16 + 64];                /* by exception number */
    bool active[16 + 64], enabled[16 + 64], pending[16 + 64], to_ns[16 + 64];
    u32 sau_ctrl, sau_rnr, sau_rbar[8], sau_rlar[8];
} cpu_state;
extern cpu_state cpu;
extern u32 cpu_tick;                /* ticks a clock cycle takes */
void cpu_reset(u32 vtor);
void cpu_run(u64 until);
void cpu_irq(int irq, bool level);  /* an interrupt line */
u32 ppb_read(u32 a);
void ppb_write(u32 a, u32 v);

/* ---- chip.c */
extern u8 *rom, *sram, *flash;
#define ROM_SIZE 0x8000u
#define SRAM_SIZE 0x82000u
#define FLASH_SIZE 0x200000u
u32 io_read(u32 a, int size);
void io_write(u32 a, u32 v, int size);
void chip_reset(int cause);         /* 0: power-up, 1: watchdog */
void chip_pad_changed(int pin);     /* the net at a GPIO has a new level */
void gpio_out_op(int what, u64 mask, u64 value);        /* what: 0 out, 1 oe; bits of mask take value */
extern u32 sio_out, sio_oe;
u32 sio_in(void);
extern bool chip_powered;

/* ---- usb.c */
u32 usb_read(u32 a, int size);
void usb_write(u32 a, u32 v, int op, int size);
extern u8 usb_dpram[4096];
u32 usb_reg(u32 off);
void usb_reset(void);

/* ---- board.c */
void board_gpio(int pin, int drive, int pull);  /* drive: 0, 1, or -1 for none; pull: 1 up, 2 down, 3 both, 0 none */
int board_gpio_level(int pin);                  /* 0 or 1 */
void board_step_analog(void);
