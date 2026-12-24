/* setup.h: what is connected to what, as the user asks for it, and what that means for the switches.
 *
 * A setup is a plain record. A command copies the present one, changes the copy and hands it to setup_apply(), which
 * refuses it as a whole or makes it so as a whole: a command that fails changes nothing. */
#pragma once
#include <stdbool.h>
#include <stdint.h>
#include "board_tables.h"

/* What can sit on a trunk's outer end: instruments 1 to 4, and the two AUX jacks, which take instrument 1's and 4's place. */
enum { INST_AUX1 = 5, INST_AUX2 = 6, N_ENDS = 7 };

/* Where it can go. */
enum { D_NONE, D_B1, D_B8 = D_B1 + 7, D_AUX1, D_AUX2, D_EXPA, D_EXPB, D_SHORT, D_OPEN, D_LOAD, D_R100, N_DEST };

typedef struct {
    uint8_t dest[N_ENDS];       /* [1] to [6] */
    uint8_t via[N_ENDS];        /* for D_AUX1 and D_AUX2: the port whose thru it takes, not its jack */
    uint8_t end[9];             /* what the instruments see at a port: enum use, U_JACK .. U_THRU */
    uint8_t board[9];           /* what the board sees there: U_OFF (terminated), U_SHORT, U_OPEN, U_LOAD */
    uint8_t link[2];            /* the ports at the ends of the attenuator link; 0: no link */
    uint8_t att_q;              /* its attenuation, quarters of a dB; at its most when there is no link */
    uint8_t meter, source;      /* the port each is at; 0: none */
} setup;

extern const char *const dest_name[N_DEST];
extern const char *const end_name[N_ENDS];

void setup_default(setup *s);                   /* nothing connected, every port terminated */
const setup *setup_now(void);

/* The throw of every switch for a setup. False: two parts of it need the same switch; both are named in the error. */
bool setup_compile(const setup *s, uint8_t sw[N_SWITCH]);

bool setup_fits(const setup *s);                /* the same question, and no error queued */

/* Check, then do. The checks: no more DC than the limit at a port that an instrument, the link or the source comes to; and what comes in where
 * the source goes: the meter listens there first, and where it cannot (instrument 1 or AUX1 has its place, or a THRU leads the source on to an
 * instrument or the link) the answer is no. force: do it unchecked. Whatever is refused has connected nobody to anything new on the way. */
bool setup_apply(const setup *s, bool force);
bool setup_apply_internal(const setup *s);      /* no checks: for what takes away, or adds the meter only */
bool setup_source_ok(void);                     /* the same checks for the source where it is now: before it is switched on */
bool setup_uses(int jack);                      /* is an instrument, the link or the source connected to it, or it as an instrument? */
void setup_park(int jack);                      /* takes off whoever that is, and nobody else */
void setup_off(void);                           /* nothing connected, by switches_off(): cannot fail */

bool setup_verify(void);                        /* do the switches still have it? If not, an error, and nothing is connected */
bool setup_no_gap(void);                        /* before a reading is believed: the RF side's supply was not away since the switches were set. The registers
                                                 * tell, and it takes the ADCs' references as well: they read 8 V beside it. (After a fault it is not known) */

bool setup_connected(const setup *s);           /* is anything connected to anything? */
int setup_user(const setup *s, int port);       /* the end connected to a port, or 0 (the link: 7, the meter: 8, the source: 9) */
int trunk_of(int end);
bool port_dc_ok(int port, bool say, float *level);  /* DC within the limit, or an open jack; say: queue the error if not. level: watch.h */

/* The limits. */
extern float limit_dc_v, limit_meter_dbm;
