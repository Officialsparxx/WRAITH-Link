// SPDX-License-Identifier: GPL-3.0-or-later
#include <Arduino.h>
#include <HWCDC.h>

#include "simulator.hpp"

#if !CONFIG_IDF_TARGET_ESP32S3 || !ARDUINO_USB_MODE || !ARDUINO_USB_CDC_ON_BOOT
#error "WRAITH-Link SIM requires ESP32-S3 hardware USB Serial/JTAG CDC."
#endif
#if defined(BOARD_HAS_PSRAM) || defined(CONFIG_SPIRAM_BOOT_INIT)
#error "Keep external PSRAM disabled on the simulator."
#endif

namespace {
HWCDC& usb = Serial;  // A UART-backed Serial cannot bind to this type.
wraith_link::Simulator simulator;
}

void setup() {
    usb.begin();
}

void loop() {
    // Consume at most one USB packet's worth of bytes before yielding.
    for (unsigned i = 0; i < 64; ++i) {
        const int byte = usb.read();
        if (byte < 0) {
            if (!HWCDC::isPlugged()) simulator = {};
            break;
        }
        const char* reply = simulator.feed(static_cast<unsigned char>(byte));
        if (reply) {
            const size_t size = strlen(reply);
            if (usb.write(reply, size) != size) {
                simulator = {};
                break;  // A partial reply must time out. Never append a fallback prompt.
            }
        }
    }
    delay(1);
}
