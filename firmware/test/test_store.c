/* test_store.c: cut the power in the middle of every single program and erase, start again, and look at every file.
 * The files' code is the board's own (src/store.c, src/flashdev.c); the flash is test/sim_flash.c. */
#include <setjmp.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "board.h"
#include "board_pins.h"
#include "errors.h"
#include "hal.h"
#include "sim_flash.h"
#include "store.h"

#define USED (512u << 10)           /* what the story touches; the rest is looked at once, at the end */

static uint64_t t_us;
static jmp_buf power;
static uint64_t now_us(void) { return t_us; }
static void die(void) { longjmp(power, 1); }

void hal_pin_out(unsigned pin, bool level) { hal_put(pin, level); }
void hal_put(unsigned pin, bool level) { if (pin == PIN_FL_CS_N) sim_flash_select(!level); }
void hal_tick(void) {}
void hal_delay_us(uint32_t us) { t_us += us; }
uint64_t hal_us(void) { return t_us; }
void board_wait_us(uint32_t us) { t_us += us; }
void board_poll(void) {}
void hal_spi(const uint8_t *out, uint8_t *in, size_t n)
{
    for (size_t i = 0; i < n; i++) {
        uint8_t r = sim_flash_byte(out ? out[i] : 0);
        if (in)
            in[i] = r;
    }
}

#define CHECK(c, ...) do { if (!(c)) { printf("FAILED line %d: %s: ", __LINE__, #c); printf(__VA_ARGS__); puts(""); exit(1); } } while (0)

/* A file's contents follow from one number, so that any mixture of two of them is found out. */
static uint8_t byte_of(unsigned id, unsigned k) { return (uint8_t)((id * 2654435761u + k * 40503u) >> 13); }

static bool put_file(const char *set, const char *name, unsigned id, unsigned n)
{
    uint8_t b[40];
    char c[32];
    snprintf(c, sizeof c, "file %u", id);
    if (!store_begin(set, name))
        return false;
    store_kind(K_S2P);
    if (!store_comment(c))
        return false;
    for (unsigned k = 0; k < n; k += sizeof b) {
        for (unsigned i = 0; i < sizeof b; i++)
            b[i] = byte_of(id, k + i);
        if (!store_data(b, sizeof b, 1))
            return false;
    }
    return store_finish();
}

static unsigned id_of(const char *set, const char *name)    /* 0: not there. Any damage ends the test */
{
    const file *f = store_find(set, name);
    char c[32];
    unsigned id;
    if (!f)
        return 0;
    CHECK(store_check(f), "%s %s", set, name);
    store_read(f, 0, c, f->comment_len);
    CHECK(sscanf(c, "file %u", &id) == 1, "%s %s: %s", set, name, c);
    for (unsigned k = 0; k < f->data_len; k++) {
        uint8_t b;
        store_read(f, f->comment_len + k, &b, 1);
        CHECK(b == byte_of(id, k), "%s %s byte %u of file %u", set, name, k, id);
    }
    return id;
}

static volatile int stage;      /* how far the story had come when the power went */

static void story(void)
{
    stage = 0;
    CHECK(put_file("USER", "A", 11, 6000), "replace A");
    stage = 1;
    CHECK(put_file("USER", "C", 13, 9000), "new C");
    stage = 2;
    CHECK(store_delete("USER", "B"), "delete B");
    stage = 3;
    CHECK(put_file("USER", "A", 21, 100), "replace A again");
    stage = 4;
}

static void look(const char *when)
{
    unsigned a = id_of("USER", "A"), b = id_of("USER", "B"), c = id_of("USER", "C"), f = id_of(FACTORY, "F");
    CHECK(f == 4, "%s: the factory's file", when);
    CHECK(a == (stage >= 4 ? 21 : stage >= 1 ? 11 : 1) || (stage == 0 && a == 11) || (stage == 3 && a == 21), "%s: A is %u at stage %d", when, a, stage);
    CHECK(b == (stage >= 3 ? 0 : 2) || (stage == 2 && b == 0), "%s: B is %u at stage %d", when, b, stage);
    CHECK(c == (stage >= 2 ? 13 : 0) || (stage == 1 && c == 13), "%s: C is %u at stage %d", when, c, stage);
}

int main(void)
{
    static uint8_t start[USED], after[USED];
    static int cuts, twice;
    flash_chip.mem = calloc(1, SIM_FLASH_SIZE);
    flash_chip.now_us = now_us;
    flash_chip.die = die;
    memset(flash_chip.mem, 0xff, SIM_FLASH_SIZE);
    CHECK(store_mount() && store_count() == 0, "an unprogrammed flash");
    store_factory_unlock();
    CHECK(put_file("USER", "A", 1, 5000) && put_file("USER", "B", 2, 300) && put_file(FACTORY, "F", 4, 4096), "the first files");
    memcpy(start, flash_chip.mem, USED);
    for (unsigned seed = 1; seed <= 12; seed++)
        for (volatile int cut = 1;; cut++) {
            memcpy(flash_chip.mem, start, USED);
            CHECK(store_mount(), "mount");
            stage = 0;
            flash_chip.die_after = cut;
            flash_chip.seed = seed * 7919u + (unsigned)cut;
            if (setjmp(power) == 0) {
                story();
                flash_chip.die_after = 0;
                look("no cut");
                break;                              /* the story ran to its end: every operation in it has been cut */
            }
            cuts++;
            /* and the power goes again while the start after it clears up */
            memcpy(after, flash_chip.mem, USED);
            for (volatile int again = 1;; again++) {
                memcpy(flash_chip.mem, after, USED);
                flash_chip.die_after = again;
                if (setjmp(power) == 0) {
                    CHECK(store_mount(), "mount after a cut");
                    flash_chip.die_after = 0;
                    break;
                }
                twice++;
                flash_chip.die_after = 0;
                CHECK(store_mount(), "mount after two cuts");
                look("after two cuts");
            }
            look("after a cut");
            int found = store_count();              /* and it can go on from there */
            CHECK(put_file("USER", "D", 99, 20000) && id_of("USER", "D") == 99, "a file after a cut");
            look("after a cut and one more file");
            CHECK(store_mount() && store_count() == found + 1 && id_of("USER", "D") == 99, "mounted again");
            look("mounted again");
        }
    CHECK(flash_chip.breaches == 0, "%d breaches of the flash's rules", flash_chip.breaches);
    for (uint32_t k = USED; k < SIM_FLASH_SIZE; k++)
        CHECK(flash_chip.mem[k] == 0xff, "the story went past %u kB", USED >> 10);
    CHECK(twice > 0, "no start after a cut had anything to clear up");
    printf("store: the power was cut at %d places, and a second time at %d: nothing that was stored was lost\n", cuts, twice);
    return 0;
}
