/* atten.h: the two step attenuators of the link, in series. They cannot be read back: what is known is what was sent. */
#pragma once
#include <stdbool.h>
#define ATT_MAX_Q 254           /* quarters of a dB: both at 31.75 dB */
void atten_init(void);          /* both to their most, which is also what they wake up with */
void atten_set(int quarters);   /* the first takes what it can, the second the rest */
int atten_now(void);
