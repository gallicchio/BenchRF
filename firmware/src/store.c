#include "store.h"
#include <string.h>
#include "board.h"
#include "errors.h"
#include "flashdev.h"
#include "util.h"

#define MAGIC 0x31465242u           /* "BRF1" */
#define SECTORS (FLASH_SIZE / FLASH_SECTOR)

typedef struct {
    uint32_t magic, seq, at, sectors;       /* at: its own address, so that a copy of a header inside a file is not one */
    uint32_t data_len, points, comment_len, comments, kind;
    char set[NAME_MAX_LEN + 4], name[NAME_MAX_LEN + 4];
    uint32_t body_crc, head_crc;
} header;
_Static_assert(sizeof(header) == 100 && sizeof(header) <= FLASH_PAGE, "header");

static file files[FILES_MAX];               /* sorted by set, then name */
static int count;
static uint32_t last_seq;
static bool present, unlocked;

static struct {
    bool open;
    header h;
    uint32_t room;                          /* sectors, from h.at */
    uint32_t written;                       /* bytes of the body in the flash, whole pages */
    uint32_t erased;                        /* sectors */
    uint8_t page[FLASH_PAGE];
    unsigned fill;
} w;

bool store_present(void) { return present; }
int store_count(void) { return count; }
const file *store_file(int i) { return &files[i]; }
void store_factory_unlock(void) { unlocked = true; }

static int order(const char *set, const char *name, const file *f)
{
    int c = strcmp(set, f->set);
    return c ? c : strcmp(name, f->name);
}

static int place(const char *set, const char *name, bool *found)
{
    int lo = 0, hi = count;
    while (lo < hi) {
        int mid = (lo + hi) / 2, c = order(set, name, &files[mid]);
        if (c == 0) {
            *found = true;
            return mid;
        }
        if (c < 0)
            hi = mid;
        else
            lo = mid + 1;
    }
    *found = false;
    return lo;
}

const file *store_find(const char *set, const char *name)
{
    bool found;
    int i = place(set, name, &found);
    return found ? &files[i] : NULL;
}

/* Make a header worthless: its first word to all zeros, which needs no erase. */
static bool kill(uint32_t at)
{
    static const uint32_t zero = 0;
    return flash_program(at, &zero, sizeof zero);
}

static void enter(const header *h)
{
    bool found;
    int i = place(h->set, h->name, &found);
    if (found) {
        /* two of one name: the power went between writing the new one and invalidating the old one. Finish that now */
        if (files[i].seq > h->seq) {
            kill(h->at);
            return;
        }
        kill(files[i].at);
    } else {
        if (count == FILES_MAX)
            return;
        memmove(&files[i + 1], &files[i], (size_t)(count - i) * sizeof *files);
        count++;
    }
    file *f = &files[i];
    memset(f, 0, sizeof *f);
    f->at = h->at;
    f->seq = h->seq;
    f->sectors = (uint16_t)h->sectors;
    f->data_len = h->data_len;
    f->points = h->points;
    f->comment_len = (uint16_t)h->comment_len;
    f->comments = (uint8_t)h->comments;
    f->kind = (uint8_t)h->kind;
    memcpy(f->set, h->set, NAME_MAX_LEN + 1);
    memcpy(f->name, h->name, NAME_MAX_LEN + 1);
}

static uint32_t head_crc(const header *h) { return crc32_add(0, h, offsetof(header, head_crc)); }

static bool good_header(const header *h, uint32_t at)
{
    return h->magic == MAGIC && h->head_crc == head_crc(h) && h->at == at && h->sectors && at / FLASH_SECTOR + h->sectors <= SECTORS
           && h->comments <= COMMENTS_MAX && !h->set[NAME_MAX_LEN] && !h->name[NAME_MAX_LEN];
}

bool store_mount(void)
{
    count = 0;
    last_seq = 0;
    unlocked = false;
    w.open = false;
    present = flash_probe();
    if (!present)
        return false;
    for (uint32_t s = 0; s < SECTORS;) {
        header h;
        uint32_t magic, at = s * FLASH_SECTOR;
        flash_read(at, &magic, sizeof magic);
        s++;
        if (magic != MAGIC)
            continue;
        flash_read(at, &h, sizeof h);
        if (!good_header(&h, at))
            continue;
        if (h.seq > last_seq)
            last_seq = h.seq;
        enter(&h);
        s += h.sectors - 1;
    }
    return true;
}

/* The longest run of sectors that no file holds. Everything not under a good header is free, whatever is written there. */
static uint32_t longest_free(uint32_t *at)
{
    static uint8_t used[SECTORS / 8];
    memset(used, 0, sizeof used);
    for (int i = 0; i < count; i++)
        for (uint32_t k = files[i].at / FLASH_SECTOR, n = files[i].sectors; n; n--, k++)
            used[k / 8] |= (uint8_t)(1u << k % 8);
    uint32_t best = 0, run = 0;
    *at = 0;
    for (uint32_t k = 0; k < SECTORS; k++) {
        run = used[k / 8] >> k % 8 & 1 ? 0 : run + 1;
        if (run > best) {
            best = run;
            *at = (k + 1 - run) * FLASH_SECTOR;
        }
    }
    return best;
}

uint32_t store_free(void)
{
    uint32_t at, n = present ? longest_free(&at) : 0;
    return n ? n * FLASH_SECTOR - FLASH_PAGE : 0;
}

bool store_name_ok(const char *s)
{
    size_t n = strlen(s);
    if (n && n <= NAME_MAX_LEN && strspn(s, "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_.-") == n
        && !same_word(s, "NONE"))
        return true;
    return err(E_FILE_NAME, "1 to %d of A-Z a-z 0-9 _ . -, and not NONE", NAME_MAX_LEN);
}

bool store_may_write(const char *set)
{
    if (!present)
        return err(E_STORAGE, "the calibration flash does not answer");
    if (same_word(set, FACTORY) && !unlocked)
        return err(E_PROTECTED, "the factory set");
    return true;
}

static bool give_up(const char *what)
{
    w.open = false;
    return err(E_STORAGE, "%s: the file is given up", what);
}

void store_kind(int kind) { w.h.kind = (uint32_t)kind; }

bool store_begin(const char *set, const char *name)
{
    if (!store_name_ok(set) || !store_name_ok(name) || !store_may_write(set))
        return false;
    if (w.open)
        return err(E_CONFLICT, "%s %s is still being written", w.h.set, w.h.name);
    if (count == FILES_MAX && !store_find(set, name))
        return err(E_FULL, "%d files", FILES_MAX);
    memset(&w, 0, sizeof w);
    w.room = longest_free(&w.h.at);
    if (!w.room)
        return err(E_FULL, "no free sector");
    w.h.magic = MAGIC;
    w.h.seq = last_seq + 1;
    strcpy(w.h.set, set);
    strcpy(w.h.name, name);
    w.open = true;
    return true;
}

/* The page in hand to the flash; the body starts at the second page. */
static bool flush(void)
{
    uint32_t to = FLASH_PAGE + w.written;
    if (!w.fill)
        return true;
    if (to + FLASH_PAGE > w.room * FLASH_SECTOR) {
        w.open = false;
        return err(E_FULL, "the file does not fit: it is given up");
    }
    while (w.erased * FLASH_SECTOR < to + FLASH_PAGE) {
        if (!flash_erase(w.h.at + w.erased * FLASH_SECTOR))
            return give_up("a sector does not erase");
        w.erased++;
    }
    if (!flash_program(w.h.at + to, w.page, w.fill))
        return give_up("a page does not program");
    w.written += FLASH_PAGE;
    w.fill = 0;
    return true;
}

static bool body(const void *data, size_t n)
{
    const uint8_t *p = data;
    w.h.body_crc = crc32_add(w.h.body_crc, data, n);
    while (n--) {
        w.page[w.fill++] = *p++;
        if (w.fill == FLASH_PAGE && !flush())
            return false;
    }
    return true;
}

bool store_comment(const char *text)
{
    size_t n = strlen(text);
    if (!w.open)
        return err(E_CONFLICT, "no file is being written");
    if (w.h.data_len)
        return err(E_CONFLICT, "comments go before the first point");
    if (n > COMMENT_MAX_LEN || w.h.comments == COMMENTS_MAX)
        return err(E_TOO_MUCH, "%d comments of %d characters at the most", COMMENTS_MAX, COMMENT_MAX_LEN);
    w.h.comments++;
    w.h.comment_len += (uint32_t)n + 1;
    return body(text, n + 1);
}

bool store_data(const void *data, size_t n, unsigned points)
{
    if (!w.open)
        return err(E_CONFLICT, "no file is being written");
    w.h.data_len += (uint32_t)n;
    w.h.points += points;
    return body(data, n);
}

bool store_finish(void)
{
    if (!w.open)
        return err(E_CONFLICT, "no file is being written");
    if (!w.h.data_len)
        return err(E_CONFLICT, "the file has no data yet");
    if (!flush())
        return false;
    /* the whole body once more, from the flash, before anything says that it is there */
    uint32_t crc = 0, n = w.h.comment_len + w.h.data_len;
    uint8_t buf[FLASH_PAGE];
    for (uint32_t at = 0; at < n; at += FLASH_PAGE) {
        uint32_t k = n - at < FLASH_PAGE ? n - at : FLASH_PAGE;
        flash_read(w.h.at + FLASH_PAGE + at, buf, k);
        crc = crc32_add(crc, buf, k);
        board_poll();                       /* 5 MB take over 2 s, which is the watchdog's patience */
    }
    if (crc != w.h.body_crc)
        return give_up("it does not read back");
    w.h.sectors = w.erased;
    w.h.head_crc = head_crc(&w.h);
    if (!flash_program(w.h.at, &w.h, sizeof w.h))
        return give_up("the header does not program");
    last_seq = w.h.seq;
    w.open = false;
    enter(&w.h);                            /* this also invalidates the file it replaces */
    return true;
}

void store_abort(void) { w.open = false; }

bool store_writing(char *set, char *name, int *kind, unsigned *points)
{
    if (!w.open)
        return false;
    strcpy(set, w.h.set);
    strcpy(name, w.h.name);
    *kind = (int)w.h.kind;
    *points = w.h.points;
    return true;
}

bool store_delete(const char *set, const char *name)
{
    bool found;
    if (!store_may_write(set))
        return false;
    int i = place(set, name, &found);
    if (!found)
        return err(E_NO_FILE, "%s %s", set, name);
    if (!kill(files[i].at))
        return err(E_STORAGE, "the header does not program");
    count--;
    memmove(&files[i], &files[i + 1], (size_t)(count - i) * sizeof *files);
    return true;
}

void store_read(const file *f, uint32_t from, void *to, size_t n)
{
    flash_read(f->at + FLASH_PAGE + from, to, n);
}

bool store_check(const file *f)
{
    file *m = &files[f - files];
    if (!m->checked) {
        uint32_t head[2], crc = 0, n = f->comment_len + f->data_len;
        uint8_t buf[FLASH_PAGE];
        flash_read(f->at + offsetof(header, body_crc), head, sizeof head);
        for (uint32_t at = 0; at < n; at += FLASH_PAGE) {
            uint32_t k = n - at < FLASH_PAGE ? n - at : FLASH_PAGE;
            store_read(f, at, buf, k);
            crc = crc32_add(crc, buf, k);
            board_poll();
        }
        m->checked = crc == head[0] ? 1 : 2;
    }
    return m->checked == 1 || err(E_STORAGE, "%s %s does not match its checksum", f->set, f->name);
}
