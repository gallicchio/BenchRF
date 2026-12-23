/* atten.h: the two step attenuators of the link, in series. They cannot be read back: what is known is what was sent. */
#pragma once
#include <stdbool.h>
#define ATT_MAX_Q 254           /* quarters of a dB: both at 31.75 dB */
void atten_init(void);          /* the lines low; nothing is sent yet */
void atten_set(int quarters);   /* the first takes what it can, the second the rest. Not without 3V3_RF: atten_sent() is false then */
int atten_now(void);
bool atten_sent(void);          /* have they been told atten_now()? */
