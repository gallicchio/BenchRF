/* sim_flash.h: a W25Q128JV as its data sheet describes it, byte by byte at its pins. */
#pragma once
#include <stdbool.h>
#include <stdint.h>

#define SIM_FLASH_SIZE (16u << 20)

typedef struct {
    uint8_t *mem;
    bool absent;
    int die_after;              /* the power goes in the middle of this many programs and erases from now; 0: never */
    void (*die)(void);          /* called then; does not return */
    unsigned seed;              /* which bits of the unfinished operation have already changed */
    uint64_t (*now_us)(void);
    int programs, erases;
    int breaches;               /* no write enable, a command while busy, a wrap at a page's end, a program that needed a 1 */
} sim_flash;

extern sim_flash flash_chip;
void sim_flash_select(bool low);
uint8_t sim_flash_byte(uint8_t in);
