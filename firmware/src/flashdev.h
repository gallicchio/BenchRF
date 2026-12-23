/* flashdev.h: the W25Q128: 16 MB for calibration files, in sectors of 4 kB that are erased whole. */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define FLASH_SIZE (16u << 20)
#define FLASH_SECTOR 4096u
#define FLASH_PAGE 256u

bool flash_probe(void);             /* does a flash of this family and size answer? */
void flash_read(uint32_t at, void *to, size_t n);
bool flash_program(uint32_t at, const void *from, size_t n);     /* any length; read back and compared */
bool flash_erase(uint32_t sector_at);                            /* one sector, looked over to be blank */
