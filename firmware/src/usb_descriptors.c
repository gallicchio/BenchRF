/* usb_descriptors.c: what BenchRF says it is on USB: a serial port (interfaces 0 and 1), and Raspberry Pi's reset interface (2), by
 * which `picotool reboot -u -f` reaches the bootloader. Windows takes its own drivers for both: the SDK's reset_interface.c
 * answers its question about the second, which is why that one must be interface 2 and bcdUSB 2.1. */
#include "tusb.h"
#include "hal.h"
#include "pico/usb_reset_interface.h"
#include "usb_ids.h"
#include "version.h"

enum { STR_LANG, STR_MAKER, STR_PRODUCT, STR_SERIAL, STR_PORT, STR_RESET, N_STR };
enum { ITF_CDC, ITF_CDC_DATA, ITF_RESET, N_ITF };

#ifdef BENCHRF_BARE                 /* firmware/bare/bare.c: by this name it is told from the board, and from others with the test ID */
#define PRODUCT FW_MODEL " bare test"
#else
#define PRODUCT FW_MODEL " RF switch matrix"
#endif

#define EP_NOTIFY 0x81
#define EP_OUT 0x02
#define EP_IN 0x82
#define RESET_DESC_LEN 9
#define MAX_POWER_MA 500            /* all that a USB 2 port may be asked for: an upper bound, nothing measured yet */

static const tusb_desc_device_t device = {
    .bLength = sizeof(tusb_desc_device_t),
    .bDescriptorType = TUSB_DESC_DEVICE,
    .bcdUSB = 0x0210,
    .bDeviceClass = TUSB_CLASS_MISC,
    .bDeviceSubClass = MISC_SUBCLASS_COMMON,
    .bDeviceProtocol = MISC_PROTOCOL_IAD,
    .bMaxPacketSize0 = CFG_TUD_ENDPOINT0_SIZE,
    .idVendor = USB_VID,
    .idProduct = USB_PID,
    .bcdDevice = 0x0100,            /* count it up when a descriptor changes: Windows remembers them by this number */
    .iManufacturer = STR_MAKER,
    .iProduct = STR_PRODUCT,
    .iSerialNumber = STR_SERIAL,
    .bNumConfigurations = 1,
};

#define TOTAL_LEN (TUD_CONFIG_DESC_LEN + TUD_CDC_DESC_LEN + RESET_DESC_LEN)
static const uint8_t configuration[] = {
    TUD_CONFIG_DESCRIPTOR(1, N_ITF, 0, TOTAL_LEN, 0, MAX_POWER_MA),
    TUD_CDC_DESCRIPTOR(ITF_CDC, STR_PORT, EP_NOTIFY, 16, EP_OUT, EP_IN, 64),
    RESET_DESC_LEN, TUSB_DESC_INTERFACE, ITF_RESET, 0, 0, TUSB_CLASS_VENDOR_SPECIFIC, RESET_INTERFACE_SUBCLASS, RESET_INTERFACE_PROTOCOL,
    STR_RESET,
};
_Static_assert(sizeof configuration == TOTAL_LEN, "a configuration's length is not what its header says");
_Static_assert(ITF_RESET == 2, "the SDK's reset_interface.c tells Windows that it is interface 2");

const uint8_t *tud_descriptor_device_cb(void) { return (const uint8_t *)&device; }

const uint8_t *tud_descriptor_configuration_cb(uint8_t index)
{
    (void)index;
    return configuration;
}

const uint16_t *tud_descriptor_string_cb(uint8_t index, uint16_t langid)
{
    static uint16_t desc[32];
    const char *const strings[N_STR] = {[STR_MAKER] = FW_MAKER, [STR_PRODUCT] = PRODUCT, [STR_SERIAL] = hal_serial(),
                                        [STR_PORT] = FW_MODEL " commands", [STR_RESET] = "Reset"};
    unsigned n = 0;
    (void)langid;
    if (index == STR_LANG) {
        desc[1] = 0x0409;
        n = 1;
    } else {
        if (index >= N_STR)
            return NULL;
        while (strings[index][n] && n < 31) {
            desc[1 + n] = (uint8_t)strings[index][n];
            n++;
        }
    }
    desc[0] = (uint16_t)(TUSB_DESC_STRING << 8 | (2 * n + 2));
    return desc;
}
