/* errors.h: the queue that :SYSTem:ERRor? empties, oldest first. The numbers are SCPI's (SCPI-99, volume 2, section 21). */
#pragma once
#include <stdbool.h>
#include <stddef.h>

enum {
    E_NONE = 0,
    E_SYNTAX = -102,          /* the line cannot be read */
    E_DATA_TYPE = -104,       /* a number or a word that is not one */
    E_TOO_MANY = -108,        /* parameters */
    E_MISSING = -109,         /* a parameter */
    E_UNDEFINED = -113,       /* no such command */
    E_EXECUTION = -200,
    E_CONFLICT = -221,        /* what is asked for needs something that is in use */
    E_RANGE = -222,
    E_TOO_MUCH = -223,
    E_ILLEGAL = -224,         /* a word that is not one of the choices */
    E_STALE = -230,           /* there is nothing to give yet */
    E_HARDWARE = -240,
    E_STORAGE = -250,
    E_FULL = -254,
    E_NO_FILE = -256,
    E_FILE_NAME = -257,
    E_PROTECTED = -258,
    E_SELFTEST = -330,
    E_QUEUE = -350,
    E_OVERRUN = -363,         /* a line too long */
    E_TIMEOUT = -365,         /* the host stopped reading in the middle of a reply */
    /* the board's own refusals are positive, as SCPI asks of device-specific errors */
    E_DC = 101,               /* DC on a port that an instrument was to be connected to */
    E_METER_LEFT = 102,       /* the meter was disconnected: too much power */
    E_LIST_STOPPED = 103,
    E_RF = 104,               /* RF comes in where the source was to go, or nobody can tell */
    E_NOT_BACK = 105,         /* what the self-test took off is not connected again */
};

/* Queue an error; detail (printf-style) follows the standard text after a semicolon. Returns false, so that a command can
 * say "return err(...)". */
bool err(int code, const char *detail, ...) __attribute__((format(printf, 2, 3)));
bool err_next(char *out, size_t size);          /* '-222,"Data out of range; ..."', taking it off; false if none */
unsigned err_count(void);
unsigned err_total(void);                       /* since power-up, for "did this command fail?" */
void err_clear(void);
