/* sim_main.c: the simulated board as a program. The firmware's core runs unchanged behind a pseudo-terminal, whose name is on the
 * first line of the output; "help" on the standard input lists what a test can plant and look at. Ends with its input. */
#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <poll.h>
#include <pty.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <termios.h>
#include <unistd.h>
#include "board.h"
#include "commands.h"
#include "hal.h"
#include "sim.h"
#include "sim_flash.h"
#include "sim_tables.h"

void sim_switches_again(void);
void sim_rf_rail(bool dead);

static int tty = -1;
static const char *serial = "SIM00001";

static const char help[] =
    "state | trace JACK | dc JACK VOLTS|open | rf JACK DBM MHZ|off | temp C\\n"
    "stuck_switch NAME THROW|off (0: terminated) | stuck_shift CHIP BIT LEVEL|off | stuck_output CHIP BIT LEVEL|off\\n"
    "standard NAME THROW OHMS|off | i2c_dead ADDRESS|off | rail_dead 0|1 | synth_dead 0|1 | number_dead 0|1 (the source's chip does not give its number) | source_level DB | flash_dead 0|1\\n"
    "flash_die N (the power goes in the middle of the Nth program or erase from now) | flash_spoil ADDRESS (flips a bit)\\n"
    "model DELAY LOSS SWITCH_NS (factors on what was computed, a switch's delay) | lengths MM SEED (every line off by up to this)\\n"
    "mismatch CLOSED OFF SEED (what a switch itself reflects, 0 to 1)\\n"
    "tap JACK FRACTION|off (a DC tap's divider is off by this)\\n"
    "rf_rail_dead 0|1 | rf_rail_gap | rf_rail_rise US1 US2 (as a gap, and the ADCs answer that late) | unlock 0|1 (the source's loop) | flicker US (its lock pin changes this often; 0: no)\\n"
    "pair NAME THROW NAME THROW DB|off (two throws that lose this when closed together)\\n"
    "met (which jacks have been connected to what, at any latch since clear)\\n"
    "advance SECONDS | later MS COMMAND | at_command COMMAND (as the next command's line ends) | trigger N | trigger_at_latch N | trigger_loop 0|1 (TRIG OUT at TRIG IN) | button port|state 0|1 | over DBM (times the meter above it) | clear";

/* ---- hal.h's last few */

const char *hal_serial(void) { return serial; }

bool hal_write(const char *s, size_t n)
{
    for (int late = 0; n;) {
        ssize_t k = write(tty, s, n);
        if (k > 0) {
            s += k;
            n -= (size_t)k;
            late = 0;
        } else if ((k < 0 && errno != EAGAIN && errno != EINTR) || late == HAL_PATIENCE_MS) {
            return false;
        } else {
            usleep(1000);
            late++;
            board_poll();
        }
    }
    return true;
}

void hal_bootloader(void)
{
    printf("{\"event\": \"bootloader\", \"oe\": %d, \"synth_rail\": %.2f}\n", S.oe, sim_synth_now().rail_v);
    fflush(stdout);
    exit(0);
}

static void power_loss(void)
{
    msync(flash_chip.mem, SIM_FLASH_SIZE, MS_SYNC);
    printf("{\"event\": \"power lost\"}\n");
    fflush(stdout);
    _exit(3);
}

static uint64_t flash_us(void) { return sim_ns() / 1000; }

/* ---- the side channel */

static int index_of(const char *s, const char *const *names, int n)
{
    for (int i = 0; i < n; i++)
        if (!strcasecmp(s, names[i]))
            return i;
    return -1;
}

static void state(void)
{
    sim_synth y = sim_synth_now();
    printf("{\"us\": %llu, \"oe\": %s, \"switches\": {", (unsigned long long)(sim_ns() / 1000), S.oe ? "true" : "false");
    for (int s = 0; s < N_SW; s++)
        printf("%s\"%s\": %d", s ? ", " : "", sim_switch_name[s], S.at[s]);
    printf("}, \"att\": [%g, %g], \"synth\": {\"rail\": %.3f, \"hz\": %.3f, \"dbm\": %g}, ", S.att[0], S.att[1], y.rail_v, y.hz, y.dbm);
    printf("\"meter_dbm\": %.3f, \"refl_dbm\": %.3f, \"over_us_max\": %.1f, ", sim_meter_dbm(), sim_reflectometer_dbm(), S.over_us_max);
    printf("\"breaches\": {\"undefined\": %d, \"direct\": %d, \"held\": %d, \"timing\": %d, \"synth\": %d, \"reference\": %d, \"backfed\": %d, "
           "\"unlocked\": %d, \"floating\": %d, \"flash\": %d}, \"poll_gap_us\": %.0f, ",
           S.breach.undefined, S.breach.direct, S.breach.held, S.breach.timing, S.breach.synth, S.breach.reference, S.breach.backfed,
           S.breach.unlocked, S.breach.floating, flash_chip.breaches, S.poll_gap_us);
    printf("\"latches\": %ld, \"bad_latches\": %d, \"trig_out\": %ld, \"led_frames\": %ld, \"flash_ops\": %d, \"leds\": [", S.latches, S.bad_latches, S.trig_out, S.led_frames,
           flash_chip.programs + flash_chip.erases);
    for (int i = 0; i < SIM_LEDS; i++)
        printf("%s%u", i ? ", " : "", S.led[i]);
    printf("]}");
}

static void met(void)
{
    printf("{");
    for (int j = 0; j < N_JK; j++) {
        printf("%s\"%s\": [", j ? ", " : "", sim_jack_name[j]);
        for (int k = 0, n = 0; k < N_JK + 2; k++)
            if (S.met[j] >> k & 1)
                printf("%s\"%s\"", n++ ? ", " : "", k < N_JK ? sim_jack_name[k] : k == N_JK ? "METER" : "SOURCE");
        printf("]");
    }
    printf("}");
}

#define LATERS 8
static struct { uint64_t us; char what[80]; } laters[LATERS];

static bool side(char *line);

static void due(uint64_t us)
{
    static bool busy;
    if (busy)
        return;
    busy = true;
    for (int i = 0; i < LATERS; i++)
        if (*laters[i].what && us >= laters[i].us) {
            char t[80];
            strcpy(t, laters[i].what);
            *laters[i].what = 0;
            side(t);
        }
    busy = false;
}

/* A side command for the moment at which the next command's line is complete: before the firmware has it, and with none of its tasks between. On a
 * busy PC the firmware's look of once a second can come between a side command and the command that follows it, and has then seen what the
 * command was meant to meet */
static char at_command[200];

/* False: not understood. What it prints is JSON; nothing printed means "ok". */
static bool side(char *line)
{
    char *v[6], *rest = NULL;
    int n = 0;
    for (char *t = strtok(line, " \t\r\n"); t && n < 6; t = strtok(NULL, " \t\r\n")) {
        v[n++] = t;
        if ((!strcmp(v[0], "later") && n == 2) || (!strcmp(v[0], "at_command") && n == 1)) {
            rest = strtok(NULL, "\r\n");
            break;
        }
    }
    if (!n)
        return false;
    bool off = !strcmp(v[n - 1], "off") || !strcmp(v[n - 1], "open");
    int jack = n > 1 ? index_of(v[1], sim_jack_name, N_JK) : -1, sw = n > 1 ? index_of(v[1], sim_switch_name, N_SW) : -1;
    double x = n > 1 ? atof(v[n - 1]) : 0;
    if (!strcmp(v[0], "help")) {
        printf("{\"help\": \"%s\"}", help);
    } else if (!strcmp(v[0], "state")) {
        state();
    } else if (!strcmp(v[0], "met")) {
        met();
    } else if (!strcmp(v[0], "rf_rail_dead") && n == 2) {
        sim_rf_rail(x != 0);
    } else if (!strcmp(v[0], "rf_rail_gap") && n == 1) {      /* gone and back before anybody can look */
        sim_rf_rail(true);
        sim_rf_rail(false);
    } else if (!strcmp(v[0], "rf_rail_rise") && n == 3) {
        sim_rf_rise(atof(v[1]), x);
    } else if (!strcmp(v[0], "unlock") && n == 2) {
        S.unlock = x != 0;
    } else if (!strcmp(v[0], "flicker") && n == 2) {
        S.flicker_us = x;
    } else if (!strcmp(v[0], "pair") && n >= 2) {
        S.pair_db = off ? 0 : x;
        if (!off) {
            if (n != 6 || sw < 0 || index_of(v[3], sim_switch_name, N_SW) < 0)
                return false;
            S.pair[0] = sw;
            S.pair[1] = atoi(v[2]);
            S.pair[2] = index_of(v[3], sim_switch_name, N_SW);
            S.pair[3] = atoi(v[4]);
        }
    } else if (!strcmp(v[0], "trace") && jack >= 0) {
        char t[400];
        sim_trace(jack, t, sizeof t);
        printf("{\"trace\": \"%s\"}", t);
    } else if (!strcmp(v[0], "dc") && jack >= 0 && n == 3) {
        sim_dc(jack, off ? NAN : x);
    } else if (!strcmp(v[0], "pin_off") && jack >= 0 && n == 3) {
        sim_dc(jack, S.dc[jack]);                   /* the taps up to now */
        S.pin_off[jack] = x != 0;
    } else if (!strcmp(v[0], "cap_off") && jack >= 0 && n == 3) {
        S.cut_ns[jack] = x;
    } else if (!strcmp(v[0], "rf") && jack >= 0 && n >= 3) {
        S.rf_dbm[jack] = off ? -INFINITY : atof(v[2]);
        if (n == 4)
            S.rf_hz = x * 1e6;
    } else if (!strcmp(v[0], "model") && n == 4) {
        sim_rf_model(atof(v[1]), atof(v[2]), x);
    } else if (!strcmp(v[0], "lengths") && n == 3) {
        sim_rf_lengths(atof(v[1]), (unsigned)atoi(v[2]));
    } else if (!strcmp(v[0], "mismatch") && n == 4) {
        sim_rf_mismatch(atof(v[1]), atof(v[2]), (unsigned)atoi(v[3]));
    } else if (!strcmp(v[0], "tap") && jack >= 0 && n == 3) {
        S.tap_off[jack] = off ? NAN : x;
    } else if (!strcmp(v[0], "temp") && n == 2) {
        S.temp = x;
    } else if (!strcmp(v[0], "stuck_switch") && sw >= 0 && n == 3) {
        S.stuck[sw] = off ? -1 : atoi(v[2]);
        sim_switches_again();
    } else if (!strcmp(v[0], "stuck_shift") && n >= 2) {
        S.chain_bit = off ? -1 : atoi(v[1]) * 8 + atoi(v[2]);
        S.chain_level = atoi(v[n - 1]);
    } else if (!strcmp(v[0], "stuck_output") && n >= 2) {
        S.out_bit = off ? -1 : atoi(v[1]) * 8 + atoi(v[2]);
        S.out_level = atoi(v[n - 1]);
        sim_switches_again();
    } else if (!strcmp(v[0], "standard") && sw >= 0 && n == 4) {
        S.std[sw][atoi(v[2]) & 15] = off ? -1 : x;
    } else if (!strcmp(v[0], "i2c_dead") && n == 2) {
        if (off)
            memset(S.dead, 0, sizeof S.dead);
        else
            S.dead[strtol(v[1], NULL, 0) & 127] = true;
    } else if (!strcmp(v[0], "rail_dead") && n == 2) {
        S.rail_dead = x != 0;
    } else if (!strcmp(v[0], "source_level") && n == 2) {
        S.source_level = x;
    } else if (!strcmp(v[0], "synth_dead") && n == 2) {
        S.synth_dead = x != 0;
    } else if (!strcmp(v[0], "number_dead") && n == 2) {
        S.number_dead = x != 0;
    } else if (!strcmp(v[0], "flash_dead") && n == 2) {
        flash_chip.absent = x != 0;
    } else if (!strcmp(v[0], "flash_die") && n == 2) {
        flash_chip.die_after = atoi(v[1]);
    } else if (!strcmp(v[0], "flash_spoil") && n == 2) {
        flash_chip.mem[strtoul(v[1], NULL, 0) % SIM_FLASH_SIZE] ^= 0x10;
    } else if (!strcmp(v[0], "advance") && n == 2) {
        for (uint64_t end = sim_ns() + (uint64_t)(x * 1e9); sim_ns() < end;) {
            sim_skip_us(1000);
            board_task();
        }
    } else if (!strcmp(v[0], "later") && rest) {
        for (int i = 0; i < LATERS; i++)
            if (!*laters[i].what) {
                laters[i].us = sim_ns() / 1000 + (uint64_t)(atof(v[1]) * 1000);
                snprintf(laters[i].what, sizeof laters[i].what, "%s", rest);
                return true;
            }
        return false;
    } else if (!strcmp(v[0], "at_command") && rest) {
        snprintf(at_command, sizeof at_command, "%s", rest);
    } else if (!strcmp(v[0], "trigger") && n == 2) {
        S.trig_in += atoi(v[1]);
    } else if (!strcmp(v[0], "trigger_loop") && n == 2) {
        S.trig_loop = x != 0;
    } else if (!strcmp(v[0], "trigger_at_latch") && n == 2) {
        S.trig_at_latch = atoi(v[1]);
    } else if (!strcmp(v[0], "button") && n == 3) {
        S.button[!strcmp(v[1], "state")] = x != 0;
    } else if (!strcmp(v[0], "over") && n == 2) {
        S.over_dbm = x;
        S.over_us = S.over_us_max = 0;
    } else if (!strcmp(v[0], "clear")) {
        hal_poll();                                 /* the gap is counted from here */
        memset(&S.breach, 0, sizeof S.breach);
        S.latches = S.trig_out = S.bad_latches = 0;
        S.over_us = S.over_us_max = S.poll_gap_us = 0;
        memset(S.met, 0, sizeof S.met);
        flash_chip.breaches = 0;
    } else {
        return false;
    }
    sim_skip_us(0);                                 /* whatever has changed is seen at once */
    return true;
}

/* ---- */

static void flash_start(const char *path)
{
    flash_chip.now_us = flash_us;
    flash_chip.die = power_loss;
    flash_chip.seed = (unsigned)getpid();
    if (!path) {
        flash_chip.mem = malloc(SIM_FLASH_SIZE);
        memset(flash_chip.mem, 0xff, SIM_FLASH_SIZE);
        return;
    }
    int fd = open(path, O_RDWR | O_CREAT, 0644);
    off_t have = lseek(fd, 0, SEEK_END);
    if (fd < 0 || (have < SIM_FLASH_SIZE && ftruncate(fd, SIM_FLASH_SIZE)))
        exit(2);
    flash_chip.mem = mmap(NULL, SIM_FLASH_SIZE, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (flash_chip.mem == MAP_FAILED)
        exit(2);
    if (have < SIM_FLASH_SIZE)
        memset(flash_chip.mem + have, 0xff, (size_t)(SIM_FLASH_SIZE - have));
}

int main(int argc, char **argv)
{
    const char *flash = NULL;
    char *fault[32];
    int faults = 0, slave;
    char name[64];
    struct termios raw;
    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--serial") && i + 1 < argc)
            serial = argv[++i];
        else if (!strcmp(argv[i], "--flash") && i + 1 < argc)
            flash = argv[++i];
        else if (!strcmp(argv[i], "--fault") && i + 1 < argc && faults < 32)
            fault[faults++] = argv[++i];
        else {
            fprintf(stderr, "usage: %s [--serial NUMBER] [--flash FILE] [--fault 'SIDE CHANNEL COMMAND'] ...\n%s\n", argv[0], help);
            return 2;
        }
    }
    sim_board_start();
    flash_start(flash);
    for (int i = 0; i < faults; i++) {
        char t[200];
        snprintf(t, sizeof t, "%s", fault[i]);
        if (!side(t)) {
            fprintf(stderr, "not understood: %s\n", fault[i]);
            return 2;
        }
    }
    cfmakeraw(memset(&raw, 0, sizeof raw));
    if (openpty(&tty, &slave, name, &raw, NULL))
        return 2;
    fcntl(tty, F_SETFL, fcntl(tty, F_GETFL) | O_NONBLOCK);
    sim_due = due;
    board_init();
    printf("{\"pty\": \"%s\"}\n", name);
    fflush(stdout);
    char line[300];
    unsigned have = 0;
    for (;;) {
        struct pollfd p[2] = {{tty, POLLIN, 0}, {0, POLLIN, 0}};
        poll(p, 2, 1);
        if (p[0].revents & POLLIN) {
            char b[256];
            ssize_t k = read(tty, b, sizeof b);
            for (ssize_t i = 0; i < k; i++) {
                if (b[i] == '\n' && *at_command) {
                    char t[sizeof at_command];
                    snprintf(t, sizeof t, "%s", at_command);
                    *at_command = 0;
                    side(t);
                }
                commands_char(b[i]);
                if (b[i] == '\n')
                    board_task();
            }
        }
        if (p[1].revents) {
            char c;
            if (read(0, &c, 1) != 1)
                return 0;
            for (;;) {                              /* one byte at a time, until the line is whole */
                if (c == '\n') {
                    line[have] = 0;
                    have = 0;
                    bool ok = side(line);
                    printf(ok ? "\n" : "{\"error\": \"not understood; try help\"}\n");
                    fflush(stdout);
                    break;
                }
                if (have < sizeof line - 1)
                    line[have++] = c;
                if (read(0, &c, 1) != 1)
                    return 0;
            }
        }
        board_task();
    }
}
