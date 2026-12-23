/* core.c: events, findings, and what emu.py calls. */
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>
#include "emu.h"

/* ---- events: a heap by time */
static event *heap[4096];
static int n_heap;
static void place(int i, event *e) { heap[i] = e; e->heap = i + 1; }
static void up(int i) { event *e = heap[i]; while (i && heap[(i - 1) / 2]->at > e->at) { place(i, heap[(i - 1) / 2]); i = (i - 1) / 2; } place(i, e); }
static void down(int i)
{
    event *e = heap[i];
    for (int c; (c = 2 * i + 1) < n_heap; i = c) {
        if (c + 1 < n_heap && heap[c + 1]->at < heap[c]->at) c++;
        if (heap[c]->at >= e->at) break;
        place(i, heap[c]);
    }
    place(i, e);
}
void event_off(event *e)
{
    if (!e->heap) return;
    int i = e->heap - 1;
    e->heap = 0;
    event *l = heap[--n_heap];
    if (l != e) { place(i, l); up(i); down(l->heap - 1); }
}
void event_at(event *e, u64 at, void (*fn)(void *), void *arg)
{
    event_off(e);
    e->at = at; e->fn = fn; e->arg = arg;
    if (n_heap == 4096) { stop("too many events"); return; }
    place(n_heap, e);
    up(n_heap++);
}
u64 event_next(void) { return n_heap ? heap[0]->at : NEVER; }
void events_run(void)
{
    while (n_heap && heap[0]->at <= now) {
        event *e = heap[0];
        u64 t = now;
        if (e->at < now) now = e->at;       /* at its own time, though an instruction has run past it */
        event_off(e);
        e->fn(e->arg);
        now = t;
    }
}

/* ---- findings */
char stop_why[512];
static struct { char kind[24], text[200]; u32 n; u64 first, last; } found[400];
static int n_found;
void finding(const char *kind, const char *fmt, ...)
{
    char t[200];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(t, sizeof t, fmt, ap);
    va_end(ap);
    for (int i = 0; i < n_found; i++)
        if (!strcmp(found[i].kind, kind) && !strcmp(found[i].text, t)) { found[i].n++; found[i].last = now; return; }
    if (n_found == 400) return;
    snprintf(found[n_found].kind, sizeof found[0].kind, "%s", kind);
    snprintf(found[n_found].text, sizeof found[0].text, "%s", t);
    found[n_found].n = 1;
    found[n_found].first = found[n_found].last = now;
    n_found++;
}
int emu_finding(int i, char *kind, char *text, u32 *n, double *first)
{
    if (i >= n_found) return 0;
    strcpy(kind, found[i].kind); strcpy(text, found[i].text); *n = found[i].n; *first = (double)found[i].first / 12e9;
    return 1;
}
void emu_findings_clear(void) { n_found = 0; }
void stop(const char *fmt, ...)
{
    if (*stop_why) return;
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(stop_why, sizeof stop_why, fmt, ap);
    va_end(ap);
}

/* ---- for emu.py */
u8 *emu_memory(int which) { return which == 0 ? rom : which == 1 ? flash : sram; }
void emu_init(void)
{
    rom = calloc(1, ROM_SIZE); flash = malloc(FLASH_SIZE); sram = calloc(1, SRAM_SIZE);
    memset(flash, 0xff, FLASH_SIZE);
}
/* Run for so long; without power only the board lives. Returns true while all is well */
int emu_run(u64 ticks)
{
    u64 until = now + ticks;
    while (now < until && !*stop_why) {
        if (chip_powered) { cpu_run(until); continue; }
        u64 t = event_next();
        now = t < until ? t : until;
        events_run();
    }
    return !*stop_why;
}
u64 emu_now(void) { return now; }
u32 emu_reg(int i) { return i < 16 ? cpu.r[i] : i == 16 ? cpu.ipsr : 0; }
u64 emu_instructions(void) { return cpu.instructions; }
