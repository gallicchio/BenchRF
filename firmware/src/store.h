/* store.h: files in the calibration flash, each with a set, a name and a kind.
 *
 * What is stored survives a loss of power at any moment. A file takes whole sectors, one after another; its header is in the
 * first page and is written last, after everything else has been read back. So a file is there whole or not at all. A file
 * that replaces another is written beside it, and only then is the old one's header made invalid. If both are found, the
 * later one counts. test/test_store.c cuts the power at every single operation and looks. */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define NAME_MAX_LEN 24
#define COMMENT_MAX_LEN 120
#define COMMENTS_MAX 100
#define FILES_MAX 512
#define FACTORY "FACTORY"           /* the set that is read-only until store_factory_unlock() */
#define SET_BOARD "BOARD"           /* the board's own sets: the DC zeros, and what the self-test has learned. The file commands */
#define SET_SELFTEST "SELFTEST"     /* .. list them and delete from them, and write nothing there: commands.c, coeff_create() */

enum { K_S1P = 1, K_S2P = 2, K_BLOB = 3 };

typedef struct {
    uint32_t at;                    /* its first sector's address */
    uint32_t seq;
    uint32_t data_len, points;
    uint16_t comment_len;
    uint8_t kind, comments, checked;   /* checked: 0 not yet, 1 good, 2 bad */
    uint16_t sectors;
    char set[NAME_MAX_LEN + 1], name[NAME_MAX_LEN + 1];
} file;

bool store_mount(void);             /* false: no flash. An empty one is fine and holds nothing */
bool store_present(void);
int store_count(void);
const file *store_file(int i);      /* in the order of their sets and names */
const file *store_find(const char *set, const char *name);
bool store_check(const file *f);    /* the whole file against its checksum, once after power-up; queues an error */
void store_read(const file *f, uint32_t from, void *to, size_t n);   /* counted from the comments' first byte; data follows them */
uint32_t store_free(void);          /* bytes in the longest free piece: the largest file that fits */

/* One file at a time is written. Each returns false with an error queued; after an error in the middle the file is given up. */
bool store_begin(const char *set, const char *name);
void store_kind(int kind);          /* before store_finish() */
bool store_comment(const char *text);           /* before the first data */
bool store_data(const void *data, size_t n, unsigned points);
bool store_finish(void);
void store_abort(void);
bool store_writing(char *set, char *name, int *kind, unsigned *points);
bool store_delete(const char *set, const char *name);
bool store_name_ok(const char *s);

void store_factory_unlock(void);    /* until the next start */
bool store_may_write(const char *set);          /* false with an error if it is the factory's and locked */
