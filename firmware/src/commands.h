/* commands.h: the command line. docs/COMMANDS.md describes every command; the table in commands.c is what is accepted, and a
 * test holds the two against each other. */
#pragma once
#include <stddef.h>

void commands_char(char c);             /* one character from the host */
void commands_run(char *line);          /* a whole line, without its end; it is taken apart in place */
