# BenchRF's firmware: Pico SDK 2 and TinyUSB, for the RP2354A. Not called by hand: `python3 firmware/build.py` finds the compiler and
# the SDK, runs this, and makes the .uf2 from what comes out.
cmake_minimum_required(VERSION 3.13)

set(PICO_SDK_PATH ${CMAKE_CURRENT_LIST_DIR}/.deps/pico-sdk CACHE PATH "the Pico SDK")
set(PICO_PLATFORM rp2350-arm-s)
set(PICO_BOARD benchrf)
set(PICO_BOARD_HEADER_DIRS ${CMAKE_CURRENT_LIST_DIR}/boards)
set(PICO_NO_PICOTOOL 1)
include(${PICO_SDK_PATH}/pico_sdk_init.cmake)

project(benchrf C CXX ASM)
set(CMAKE_C_STANDARD 11)
pico_sdk_init()

# the core, which the simulator runs as well, and the hardware's own three files
set(CORE adc atten board board_tables commands dczero detector errors flashdev judge lists meter panel selftest setup source store switches synth util watch)
list(TRANSFORM CORE PREPEND src/)
list(TRANSFORM CORE APPEND .c)
set(OURS ${CORE} src/hal_rp2350.c src/main.c src/usb_descriptors.c)
set(RESET ${PICO_SDK_PATH}/src/rp2_common/pico_stdio_usb/reset_interface.c)
# the test build that touches no pin (bare/bare.c), in a build folder of its own: python3 firmware/build.py --bare
if(BENCHRF_BARE)
    set(BARE bare/bare.c test/sim_board.c test/sim_rf.c test/sim_flash.c)
    list(APPEND OURS ${BARE})
endif()
add_executable(benchrf ${OURS} ${RESET})
if(BENCHRF_BARE)
    target_compile_definitions(benchrf PRIVATE BENCHRF_BARE)
    target_include_directories(benchrf PRIVATE bare test)
endif()
target_include_directories(benchrf PRIVATE src ${PICO_SDK_PATH}/src/rp2_common/pico_stdio_usb/include)
target_compile_definitions(benchrf PRIVATE
    PICO_STDIO_USB_ENABLE_RESET_VIA_VENDOR_INTERFACE=1
    PICO_STDIO_USB_RESET_INTERFACE_SUPPORT_RESET_TO_BOOTSEL=1
    PICO_STDIO_USB_RESET_INTERFACE_SUPPORT_RESET_TO_FLASH_BOOT=1
    PICO_STDIO_USB_RESET_INTERFACE_SUPPORT_MS_OS_20_DESCRIPTOR=1
    PICO_STDIO_USB_RESET_BOOTSEL_INTERFACE_DISABLE_MASK=0
    PICO_STDIO_USB_RESET_BOOTSEL_FIXED_ACTIVITY_LED=1       # and none is named: hal_rp2350.c says why
    PICO_STDIO_USB_RESET_RESET_TO_FLASH_DELAY_MS=100
    PICO_STDIO_USB_ENABLE_RESET_VIA_BAUD_RATE=0
    PICO_STACK_SIZE=0x1000                  # all of SCRATCH_Y, not the SDK's 2 KB
)
# our own files: every warning is an error. The SDK's are left as they are
set_source_files_properties(${OURS} PROPERTIES COMPILE_OPTIONS "-Wall;-Wextra;-Wshadow;-Werror;-fstack-usage")
target_link_libraries(benchrf
    pico_stdlib
    pico_unique_id
    pico_usb_reset_interface
    hardware_i2c
    hardware_pio
    hardware_spi
    hardware_watchdog
    tinyusb_device
)
pico_enable_stdio_uart(benchrf 0)
pico_enable_stdio_usb(benchrf 0)
target_link_options(benchrf PRIVATE "LINKER:-Map=benchrf.map")
