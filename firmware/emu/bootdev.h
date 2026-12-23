/* bootdev.h: what only the boot ROM uses, part of chip.c: OTP, QMI with the flash in the package, SHA-256, the random numbers. */
static bool boot_block(u32 a) { (void)a; return false; }
static u32 boot_read(u32 a) { return *cell(a); }
static void boot_write(u32 a, u32 v) { *cell(a) = v; }
static bool boot_window(u32 a) { return a >> 28 == 1; }
static u32 boot_window_read(u32 a) { (void)a; return 0xffffffff; }
static void boot_window_write(u32 a, u32 v) { (void)a; (void)v; }
static void boot_reset(void) {}
