#include "errors.h"
#include <stdarg.h>
#include <stdio.h>
#include <string.h>

#define DEPTH 16
#define DETAIL 96

static struct { short code; char detail[DETAIL]; } queue[DEPTH];
static unsigned first, count, total;

static const struct { short code; const char *text; } texts[] = {
    {E_SYNTAX, "Syntax error"}, {E_DATA_TYPE, "Data type error"}, {E_TOO_MANY, "Parameter not allowed"},
    {E_MISSING, "Missing parameter"}, {E_UNDEFINED, "Undefined header"}, {E_EXECUTION, "Execution error"},
    {E_CONFLICT, "Settings conflict"}, {E_RANGE, "Data out of range"}, {E_TOO_MUCH, "Too much data"},
    {E_ILLEGAL, "Illegal parameter value"}, {E_STALE, "Data corrupt or stale"}, {E_HARDWARE, "Hardware error"},
    {E_STORAGE, "Mass storage error"}, {E_FULL, "Media full"}, {E_NO_FILE, "File name not found"},
    {E_FILE_NAME, "File name error"}, {E_PROTECTED, "Media protected"}, {E_SELFTEST, "Self-test failed"},
    {E_QUEUE, "Queue overflow"}, {E_OVERRUN, "Input buffer overrun"}, {E_DC, "DC on the port"},
    {E_METER_LEFT, "Meter disconnected"}, {E_LIST_STOPPED, "List stopped"}, {E_RF, "RF on the port"},
    {E_TIMEOUT, "Time out error"}, {E_NOT_BACK, "Not connected again"}};

bool err(int code, const char *detail, ...)
{
    total++;
    if (count == DEPTH) {                           /* the oldest are kept, and the last says that some are missing */
        unsigned last = (first + DEPTH - 1) % DEPTH;
        queue[last].code = E_QUEUE;
        queue[last].detail[0] = 0;
        return false;
    }
    unsigned at = (first + count++) % DEPTH;
    va_list ap;
    va_start(ap, detail);
    queue[at].code = (short)code;
    vsnprintf(queue[at].detail, DETAIL, detail, ap);
    va_end(ap);
    for (char *p = queue[at].detail; *p; p++)       /* what the host sent may be quoted here: keep the reply one string */
        if (*p == '"' || *p < ' ' || *p > '~')
            *p = '\'';
    return false;
}

bool err_next(char *out, size_t size)
{
    if (!count) {
        snprintf(out, size, "0,\"No error\"");
        return false;
    }
    const char *text = "Error";
    for (size_t i = 0; i < sizeof texts / sizeof *texts; i++)
        if (texts[i].code == queue[first].code)
            text = texts[i].text;
    snprintf(out, size, "%d,\"%s%s%s\"", queue[first].code, text, queue[first].detail[0] ? "; " : "", queue[first].detail);
    first = (first + 1) % DEPTH;
    count--;
    return true;
}

unsigned err_count(void) { return count; }
unsigned err_total(void) { return total; }
void err_clear(void) { count = 0; }
