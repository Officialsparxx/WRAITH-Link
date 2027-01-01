// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <stddef.h>
#include <stdio.h>
#include <string.h>

namespace wraith_link {

// USB-only synthetic peer. No raw transport, GPIO or vehicle operations.
class Simulator {
public:
    // The reply, when present, remains valid until the next input byte.
    const char* feed(unsigned char byte) {
        if (byte == '\n' && used_ == 0 && !reject_) {
            return nullptr;  // Optional LF after CR.
        }
        if (byte != '\r') {
            // Discard the entire malformed line. Never parse a valid suffix
            // or echo an embedded prompt, line break, NUL or control byte.
            if (reject_ || used_ == sizeof(command_) - 1 ||
                !((byte >= 'A' && byte <= 'Z') || (byte >= '0' && byte <= '9'))) {
                reject_ = true;
            } else {
                command_[used_++] = static_cast<char>(byte);
            }
            return nullptr;
        }

        command_[used_] = '\0';
        used_ = 0;
        if (reject_ || !command_[0]) {
            reject_ = false;
            return "?\r>";  // An empty command never repeats a request.
        }
        const bool echo = echo_ || matches("ATZ");  // Echo ATE0 before disabling echo.
        const char* payload = execute();
        const int n = snprintf(reply_, sizeof(reply_), "%s%s%s\r>",
                               echo ? command_ : "", echo ? "\r" : "", payload);
        return n > 0 && static_cast<size_t>(n) < sizeof(reply_) ? reply_ : "?\r>";
    }

private:
    char command_[6]{};  // Longest accepted commands are ATTP2 and ATDPN.
    char reply_[48]{};   // At most 5 echoed bytes, CR, 29 frame bytes, CR and prompt.
    size_t used_ = 0;
    bool reject_ = false;
    bool echo_ = true;
    bool vpw_ = false;

    bool matches(const char* text) const { return strcmp(command_, text) == 0; }

    const char* execute() {
        if (matches("ATZ")) {
            echo_ = true;
            vpw_ = false;
        }
        if (matches("ATZ") || matches("ATI")) {
            return "WRAITH-Link SIM";
        }
        if (matches("ATE0")) {
            echo_ = false;
            return "OK";
        }
        if (matches("ATM0") || matches("ATL0") || matches("ATS1") || matches("ATH1")) {
            return "OK";
        }
        if (matches("ATTP2") || matches("ATPC")) {
            vpw_ = matches("ATTP2");
            return "OK";
        }
        if (vpw_) {
            if (matches("0100")) return "48 6B 10 41 00 08 10 80 00 BB";
            if (matches("ATDPN")) return "2";
            if (matches("010C")) return "48 6B 10 41 0C 1A F8 B2";
        }
        return "?";
    }
};

}  // namespace wraith_link
