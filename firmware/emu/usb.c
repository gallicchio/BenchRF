/* usb.c: the RP2350's USB controller as a device, packet by packet, and a full-speed host at the other end of the cable. The host does
 * what a PC does in the order a PC does it, and holds the device to the protocol: data toggles, packet sizes, time-outs. */
#include <stdlib.h>
#include <string.h>
#include "emu.h"

u8 usb_dpram[4096];
static u32 addr_ctrl, main_ctrl, sie_ctrl, sie_status, buff_status, abort_r, abort_done, stall_arm, muxing, usbpwr, inte, intf, sof_rd;
static bool sof_flag;
static u32 which_half;              /* BUFF_CPU_SHOULD_HANDLE: the half that was done last, a bit an end point */
static int sel[16][2];              /* which half of a double buffer is next: [ep][0 IN, 1 OUT] */
extern bool chip_usb_clock(void);
extern int board_usb_attach(bool pull_up);      /* 1: the host sees a full-speed device, 0: nothing, -1: something else */

#define DP32(o) (*(u32 *)(void *)(usb_dpram + (o)))
enum { S_BUS_RESET = 1u << 19, S_SETUP = 1u << 17, S_CONNECTED = 1u << 16, S_RESUME = 1u << 11, S_SUSPENDED = 1u << 4, S_VBUS = 1 };

static u32 intr(void)
{
    return (u32)!!buff_status << 4 | (sie_status >> 31) << 5 | (sie_status >> 19 & 1) << 12 | (sie_status >> 4 & 1) << 14 | (sie_status >> 11 & 1) << 15
           | (sie_status >> 17 & 1) << 16 | (u32)sof_flag << 17 | (sie_status >> 18 & 1) << 3;
}
static void irq(void) { cpu_irq(14, ((intr() & inte) | intf) != 0); }
static void attach_check(void);

u32 usb_read(u32 r, int size)
{
    (void)size;
    switch (r) {
    case 0x00: return addr_ctrl; case 0x40: return main_ctrl;
    case 0x48: { u32 v = sof_rd; sof_flag = false; irq(); return v; }
    case 0x4c: return sie_ctrl; case 0x50: return sie_status | (usbpwr >> 2 & 1); case 0x58: return buff_status; case 0x5c: return which_half;
    case 0x60: return abort_r; case 0x64: return abort_done; case 0x68: return stall_arm; case 0x74: return muxing; case 0x78: return usbpwr;
    case 0x8c: return intr(); case 0x90: return inte; case 0x94: return intf; case 0x98: return (intr() & inte) | intf;
    }
    return 0;
}
static u32 with(u32 old, u32 v, int op) { return op == 1 ? old ^ v : op == 2 ? old | v : op == 3 ? old & ~v : v; }
void usb_write(u32 r, u32 v, int op, int size)
{
    (void)size;
    if (op < 0) return;             /* a write to the DPRAM: the controller looks at it when a packet comes */
    switch (r) {
    case 0x00: addr_ctrl = with(addr_ctrl, v, op); break;
    case 0x40: main_ctrl = with(main_ctrl, v, op); attach_check(); break;
    case 0x4c: sie_ctrl = with(sie_ctrl, v, op); attach_check(); break;
    case 0x50: if (op != 2) sie_status &= ~(v & 0xff0f0810); break;             /* written with a 1: cleared */
    case 0x58: if (op != 2) buff_status &= ~v; break;
    case 0x60: abort_r = with(abort_r, v, op); abort_done |= abort_r; break;
    case 0x64: if (op != 2) abort_done &= ~v; break;
    case 0x68: stall_arm = with(stall_arm, v, op); break;
    case 0x74: muxing = with(muxing, v, op); attach_check(); break;
    case 0x78: usbpwr = with(usbpwr, v, op); break;
    case 0x90: inte = with(inte, v, op); break;
    case 0x94: intf = with(intf, v, op); break;
    }
    irq();
}

/* ---- the host */
typedef struct { u8 *p; size_t n, room; } bytes;
static void put(bytes *b, const u8 *p, size_t n)
{
    if (b->n + n > b->room) { b->room = (b->n + n) * 2 + 256; b->p = realloc(b->p, b->room); }
    memcpy(b->p + b->n, p, n);
    b->n += n;
}
static void take(bytes *b, size_t n) { memmove(b->p, b->p + n, b->n - n); b->n -= n; }

static struct {
    int state;                      /* 0 nothing attached, 1 debounce, 2 resetting, 3 running, 4 suspended */
    int addr;
    u32 frame;
    event ev;
    u8 setup[8], data[1024];
    int stage, len, got, want;      /* a control transfer: 0 none, 1 setup, 2 data, 3 status, 4 done */
    int result;                     /* 0 good, 1 stalled, 2 no answer */
    bool toggle0;
    u64 patience;
    bool tog[16][2];
    int bulk_in, bulk_out, irq_in;  /* the CDC interface's end points; 0: not configured */
    bytes out, in;
    bool halted, refuse;            /* refuse: a PC program that does not read: the host stops asking once its buffer is full */
    u64 naks, packets, last_in;
    u32 frame_used;
    int retries;
} host;
u64 usb_first_seen, usb_configured_at;

enum { NAK = -1, STALLED = -2, NONE = -3 };
static u32 bufctl_at(int ep, int out) { return 0x80 + 8 * (u32)ep + 4 * (u32)out; }

/* One packet into or out of the device's buffers; the length that went, or why not */
static int packet(int ep, int out, u8 *p, int len, bool tog)
{
    u32 at = bufctl_at(ep, out), bc = DP32(at), ec = ep ? DP32(0x08 + 8 * (u32)(ep - 1) + 4 * (u32)out) : 1u << 31;
    if (!(main_ctrl & 1) || !(muxing & 1) || !chip_usb_clock()) return NONE;
    if ((int)(addr_ctrl & 127) != host.addr) return NONE;
    if (!(ec >> 31)) return NONE;
    bool dbl = ep ? ec >> 30 & 1 : sie_ctrl >> 30 & 1;
    if (!dbl || bc >> 12 & 1) sel[ep][out] = 0;
    if (bc >> 12 & 1) DP32(at) = bc &= ~(1u << 12);
    int h = dbl ? sel[ep][out] : 0;
    u32 b = bc >> 16 * h & 0xffff;
    if ((bc >> 11 & 1) && (ep || stall_arm >> out & 1)) return STALLED;
    if (!(b >> 10 & 1)) return NAK;
    u32 buf = ep ? (ec & 0xffc0) + 64 * (u32)h : 0x100 + (u32)h * 64;
    if (buf + 64 > 4096) { finding("usb", "end point %d's buffer lies outside the DPRAM", ep); return NONE; }
    if (!out) {
        if (!(b >> 15 & 1)) return NAK;
        int n = (int)(b & 0x3ff);
        if (n > 64) { finding("usb", "end point %d sends %d bytes in a packet", ep, n); n = 64; }
        if ((b >> 13 & 1) != tog) { finding("usb", "end point %d IN: DATA%u where the host expects DATA%d: it is thrown away as a repetition", ep, b >> 13 & 1, tog); n = -10 - n; }
        else memcpy(p, usb_dpram + buf, (size_t)n);
        b &= ~0x8400u;
        len = n;
    } else {
        if ((b >> 13 & 1) != tog) { sie_status |= 1u << 31; finding("usb", "end point %d OUT: the device expects DATA%u and gets DATA%d", ep, b >> 13 & 1, tog); return len; }
        if (len > (int)(b & 0x3ff)) { finding("usb", "end point %d OUT: %d bytes into a buffer of %u", ep, len, b & 0x3ff); }
        memcpy(usb_dpram + buf, p, (size_t)len);
        b = (b & ~0x7ffu) | (u32)len | 0x8000u;
    }
    DP32(at) = (bc & ~(0xffffu << 16 * h)) | b << 16 * h;
    if (dbl) sel[ep][out] ^= 1;
    if (!dbl || h == 1 || (ep ? ec >> 29 & 1 : 1)) { u32 m = 1u << (2 * ep + out); which_half = h ? which_half | m : which_half & ~m; buff_status |= m; irq(); }
    host.packets++;
    return len;
}

static void again(u64 t);
static u64 wire(int n) { return NS((8 + 8 * (n + 3) + 60 + 40) * 1000 / 12 * 7 / 6); }        /* token, data, handshake, turn-rounds, some stuffing */

static bool control_step(u64 *spent)        /* one transaction of the control transfer that is on; false: nothing to do */
{
    u8 buf[64];
    int r, in = host.setup[0] >> 7;
    if (host.stage == 0 || host.stage == 4) return false;
    if (now > host.patience) { host.stage = 4; host.result = 2; return false; }
    if (host.stage == 1) {
        if ((int)(addr_ctrl & 127) != host.addr || !(main_ctrl & 1) || !chip_usb_clock()) { *spent = US(20); return true; }
        if (sie_status & S_SETUP) finding("usb", "a SETUP packet comes before the last one was read");
        memcpy(usb_dpram, host.setup, 8);
        stall_arm = 0;
        sie_status |= S_SETUP;
        irq();
        host.stage = host.want ? 2 : 3;
        host.toggle0 = true;
        host.got = 0;
        *spent = wire(8);
        return true;
    }
    if (host.stage == 2 && in) {
        r = packet(0, 0, buf, 0, host.toggle0);
        *spent = wire(r > 0 ? r : 0);
        if (r == STALLED) { host.stage = 4; host.result = 1; return true; }
        if (r < 0) return true;
        if (host.got + r > host.want) { finding("usb", "more data than wLength in the answer to %02x %02x", host.setup[0], host.setup[1]); r = host.want - host.got; }
        memcpy(host.data + host.got, buf, (size_t)r);
        host.got += r;
        host.toggle0 = !host.toggle0;
        if (r < 64 || host.got == host.want) { host.stage = 3; host.toggle0 = true; }
        return true;
    }
    if (host.stage == 2) {
        int n = host.want - host.got > 64 ? 64 : host.want - host.got;
        r = packet(0, 1, host.data + host.got, n, host.toggle0);
        *spent = wire(n);
        if (r == STALLED) { host.stage = 4; host.result = 1; return true; }
        if (r < 0) return true;
        host.got += n;
        host.toggle0 = !host.toggle0;
        if (host.got == host.want) { host.stage = 3; host.toggle0 = true; }
        return true;
    }
    if (in && host.want) r = packet(0, 1, buf, 0, true); else r = packet(0, 0, buf, 0, true);
    *spent = wire(0);
    if (r == STALLED) { host.stage = 4; host.result = 1; }
    else if (r >= 0) { host.stage = 4; host.result = 0; if (host.setup[0] == 0 && host.setup[1] == 5) host.addr = host.setup[2]; }
    return true;
}

static void frame_step(void *x)
{
    (void)x;
    static bool nak_in, nak_out;
    u64 ms = now / MS(1), spent = 0;
    if (host.state == 1) { host.state = 2; again(MS(15)); return; }                     /* debounced: now SE0 for 15 ms */
    if (host.state == 2) {
        host.state = 3;
        host.addr = 0;
        host.bulk_in = host.bulk_out = host.irq_in = 0;
        memset(host.tog, 0, sizeof host.tog);
        memset(sel, 0, sizeof sel);
        sie_status = (sie_status & ~S_SUSPENDED) | S_BUS_RESET | S_CONNECTED;
        irq();
        again(MS(10));
        return;
    }
    if (host.state != 3) return;
    if (ms != host.frame) {                                                             /* start of frame */
        host.frame = (u32)ms;
        sof_rd = (sof_rd + 1) & 0x7ff;
        sof_flag = true;
        host.frame_used = 0;
        nak_in = nak_out = false;
        irq();
        if (host.irq_in && ms % 16 == 0) { u8 b[64]; int r = packet(host.irq_in, 0, b, 0, host.tog[host.irq_in][0]); if (r >= 0) host.tog[host.irq_in][0] ^= 1; spent += wire(8); }
    }
    u64 left = MS(ms + 1) - now;
    if (left < US(70)) { again(left); return; }
    if (control_step(&spent)) { again(spent); return; }
    if (host.bulk_in && !nak_in && !(host.refuse && host.in.n >= 4096)) {
        u8 b[64];
        int r = packet(host.bulk_in, 0, b, 0, host.tog[host.bulk_in][0]);
        spent += wire(r > 0 ? r : 0);
        if (r >= 0) { put(&host.in, b, (size_t)r); host.tog[host.bulk_in][0] ^= 1; host.last_in = now; }
        else if (r == NAK) { host.naks++; nak_in = false; spent += US(12); }
        else nak_in = true;
    }
    if (host.bulk_out && host.out.n) {
        int n = host.out.n > 64 ? 64 : (int)host.out.n;
        int r = packet(host.bulk_out, 1, host.out.p, n, host.tog[host.bulk_out][1]);
        spent += wire(n);
        if (r >= 0) { take(&host.out, (size_t)n); host.tog[host.bulk_out][1] ^= 1; }
        else { host.naks++; spent += US(20); }
    }
    again(spent ? spent : left);
}
static void again(u64 t) { event_at(&host.ev, now + (t ? t : 1), frame_step, NULL); }

static void attach_check(void)
{
    bool up = (sie_ctrl >> 16 & 1) && (muxing & 1) && !(sie_ctrl >> 18 & 1);
    int a = board_usb_attach(up);
    if (a == 1 && host.state == 0) {
        if (!usb_first_seen) usb_first_seen = now;
        host.state = 1;
        again(MS(100));
    } else if (a != 1 && host.state) {
        host.state = 0;
        event_off(&host.ev);
        host.stage = 0;
        host.bulk_in = host.bulk_out = host.irq_in = 0;
    }
}
void usb_replug(void) { attach_check(); }
void usb_reset(void)
{
    addr_ctrl = main_ctrl = sie_status = buff_status = abort_r = abort_done = stall_arm = muxing = usbpwr = inte = intf = 0;
    sie_ctrl = 1u << 15;
    memset(usb_dpram, 0x5a, sizeof usb_dpram);
    attach_check();
    cpu_irq(14, false);
}

/* ---- for the Python side */
int emu_usb_state(void) { return host.state; }
void emu_usb_control(const u8 *setup, const u8 *data)
{
    memcpy(host.setup, setup, 8);
    host.want = setup[6] | setup[7] << 8;
    if (host.want > 1024) host.want = 1024;
    if (!(setup[0] >> 7) && host.want) memcpy(host.data, data, (size_t)host.want);
    host.stage = 1;
    host.result = 2;
    host.patience = now + MS(5000);
}
int emu_usb_control_done(void) { return host.stage == 4 ? 1 + host.result : 0; }
int emu_usb_control_data(u8 *p) { memcpy(p, host.data, (size_t)host.got); return host.got; }
void emu_usb_endpoints(int in, int out, int irq_in) { host.bulk_in = in; host.bulk_out = out; host.irq_in = irq_in; host.out.n = host.in.n = 0; if (!usb_configured_at) usb_configured_at = now; }
void emu_usb_send(const u8 *p, int n) { put(&host.out, p, (size_t)n); }
int emu_usb_unsent(void) { return (int)host.out.n; }
int emu_usb_got(void) { return (int)host.in.n; }
void emu_usb_refuse(int on) { host.refuse = on; }
int emu_usb_take(u8 *p, int n) { if (n > (int)host.in.n) n = (int)host.in.n; memcpy(p, host.in.p, (size_t)n); take(&host.in, (size_t)n); return n; }
/* the host goes to sleep, or wakes the device up again */
void emu_usb_suspend(int on)
{
    if (on && host.state == 3) { host.state = 4; event_off(&host.ev); sie_status |= S_SUSPENDED; irq(); }
    else if (!on && host.state == 4) { host.state = 3; sie_status = (sie_status & ~S_SUSPENDED) | S_RESUME; irq(); again(MS(1)); }
}
void emu_usb_bus_reset(void) { host.state = 2; host.stage = 0; again(MS(15)); }
