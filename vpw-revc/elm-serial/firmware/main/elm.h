// SPDX-License-Identifier: GPL-3.0-or-later
// A bounded, single-client ELM-style command port. No vehicle output API.
// Compiled into the ESP32-S3 input-only profile and the native test peers.
#pragma once
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#if defined(WL_TEST_PEER) && defined(ESP_PLATFORM)
#error "The synthetic responder is for native client tests only."
#endif

#ifdef WL_TEST_PEER
#ifdef WL_BENCH_VBAT
#define WL_ID "ELM327-compatible WRAITH-Link SIM VBAT-SIM"
#define WL_DESC "WRAITH-Link SIM, synthetic data and voltage"
#else
#define WL_ID "ELM327-compatible WRAITH-Link SIM"
#define WL_DESC "WRAITH-Link synthetic VPW test peer"
#endif
typedef enum { WL_SUPPORT, WL_RPM } WlRead;
// Native test implementation. Only an enum crosses this boundary.
bool wl_sample(WlRead which, uint8_t frame[12], size_t *length);
#elif defined(WL_BENCH_VBAT)
#define WL_ID "ELM327-compatible WRAITH-Link RX VBAT-SIM"
#define WL_DESC "WRAITH-Link RX, simulated 12.6V, no ECU requests"
#else
#define WL_ID "ELM327-compatible WRAITH-Link RX"
#define WL_DESC "WRAITH-Link Rev C VPW monitor only"
#endif

typedef struct {
    bool echo, lf, headers, spaces, automatic, have_protocol;
    bool disabled, monitor, invalid, skip_lf, stop_tail;
    unsigned used;
    char line[49], reply[128];
} WlElm;

static inline void wl_init(WlElm *s) {
    *s = (WlElm){.echo=true, .spaces=true, .automatic=true};
}

static inline uint8_t wl_crc(const uint8_t *p, size_t n) {
    unsigned crc = 0xff;
    while (n--) {
        crc ^= *p++;
        for (int i = 0; i < 8; ++i)
            crc = ((crc << 1) ^ ((crc & 128) ? 0x1d : 0)) & 255;
    }
    return (uint8_t)(crc ^ 0xff);
}

static inline bool wl_valid(const uint8_t *data, size_t n) {
    return n >= 2 && n <= 12 && wl_crc(data, n-1) == data[n-1];
}

static inline void wl_format(const WlElm *s, const uint8_t *data, size_t n, char out[40]) {
    // J1850 VPW three-byte headers. Header-on includes the checksum.
    static const char hex[] = "0123456789ABCDEF";
    size_t a = s->headers ? 0 : 3, b = s->headers ? n : n-1;
    unsigned k = 0;
    for (size_t i = a; i < b; ++i) {
        if (i != a && s->spaces) out[k++] = ' ';
        out[k++] = hex[data[i] >> 4];
        out[k++] = hex[data[i] & 15];
    }
    out[k] = '\0';
}

// Only unsolicited, fully observed monitor records take this path.
// They never become the response to a later 0100.
static inline const char *wl_observed(WlElm *s, const uint8_t *data, size_t n) {
    if (!s->monitor || !wl_valid(data, n)) return NULL;
    // Without headers display only recognized OBD headers. Do not strip
    // three bytes from an arbitrary Class 2 frame with an unknown format.
    if (!s->headers && (n < 5 || !((data[0] == 0x48 && data[1] == 0x6b) ||
                                    (data[0] == 0x68 && data[1] == 0x6a)))) return NULL;
    char body[40];
    wl_format(s, data, n, body);
    snprintf(s->reply, sizeof s->reply, "%s%s", body, s->lf ? "\r\n" : "\r");
    return s->reply;
}

static inline const char *wl_stop(WlElm *s, const char *reason) {
    s->monitor = false;
    snprintf(s->reply, sizeof s->reply, "%s%s>", reason, s->lf ? "\r\n" : "\r");
    return s->reply;
}

static inline const char *wl_request(WlElm *s, bool rpm, char out[40]) {
    if (s->disabled) return "UNABLE TO CONNECT";
#ifdef WL_TEST_PEER
    uint8_t frame[12] = {0};
    size_t n = 0;
    if (!wl_sample(rpm ? WL_RPM : WL_SUPPORT, frame, &n)) return "UNABLE TO CONNECT";
    if (n != (rpm ? 8u : 10u) || !wl_valid(frame, n) ||
        memcmp(frame, "\x48\x6B\x10\x41", 4) != 0 || frame[4] != (rpm ? 0x0c : 0))
        return "DATA ERROR";
    s->have_protocol = true;
    wl_format(s, frame, n, out);
    return out;
#else
    // No vehicle backend or synthetic values in the device build. Do not
    // issue a request, infer a response, or reuse the last monitor frame.
    (void)rpm;
    (void)out;
    return "UNABLE TO CONNECT";
#endif
}

static inline const char *wl_execute(WlElm *s, const char *cmd, char result[40]) {
    if (!strcmp(cmd,"ATZ") || !strcmp(cmd,"ATWS") || !strcmp(cmd,"ATD")) {
        wl_init(s);
        return !strcmp(cmd, "ATD") ? "OK" : WL_ID;
    }
    if (!strcmp(cmd,"ATI")) return WL_ID;
    if (!strcmp(cmd,"AT@1")) return WL_DESC;
#ifdef WL_BENCH_VBAT
    // Lab-only client precheck. No physical sensor, power control, OBD
    // voltage PID, calibration, runtime switch or connection-state change.
    if (!strcmp(cmd,"ATRV")) return "12.6V";
#endif
    if (!strcmp(cmd,"ATM0")) return "OK";  // all state is volatile
    if (!strcmp(cmd,"ATPC")) {
        s->have_protocol = false;
        return "OK";
    }
    if (strlen(cmd) == 4 && cmd[0] == 'A' && cmd[1] == 'T' && (cmd[3]=='0' || cmd[3]=='1')) {
        bool on = cmd[3] == '1';
        switch (cmd[2]) {
            case 'E': s->echo = on; return "OK";
            case 'L': s->lf = on; return "OK";
            case 'H': s->headers = on; return "OK";
            case 'S': s->spaces = on; return "OK";
        }
    }
    if (!strncmp(cmd,"ATSP",4) || !strncmp(cmd,"ATTP",4)) {
        const char *p = cmd+4;
        // ELM327DSJ p.26. SP A0 and SP 0A select AUTO without saving.
        // ELMduino defers its initial 0100 until SP A0 returns OK.
        if (cmd[2] == 'S' && (!strcmp(p,"A0") || !strcmp(p,"0A"))) p = "0";
        s->disabled = strcmp(p,"0") && strcmp(p,"2") && strcmp(p,"A2");
        s->have_protocol = false;
        s->automatic = strcmp(p,"2") != 0;
        if (s->disabled) return "?";
        s->have_protocol = !strcmp(p,"A2");
        return "OK";
    }
    if (!strcmp(cmd,"ATDPN")) {
        if (s->disabled) return "?";
        return s->automatic ? (s->have_protocol ? "A2" : "A0") : "2";
    }
    if (!strcmp(cmd,"ATDP")) {
        if (s->disabled) return "?";
        return s->automatic ? (s->have_protocol ? "AUTO, SAE J1850 VPW" : "AUTO") : "SAE J1850 VPW";
    }
    if (!strcmp(cmd,"ATMA")) {
        if (s->disabled || (s->automatic && !s->have_protocol)) return "?";
        s->monitor = true;
        return NULL;
    }
    if (!strcmp(cmd,"0100") || !strcmp(cmd,"01001")) return wl_request(s, false, result);
    if (!strcmp(cmd,"010C") || !strcmp(cmd,"010C1")) return wl_request(s, true, result);
    return "?";
}

// One byte at a time. Valid replies are NUL-terminated until the next call.
// Reject the whole damaged line, including any valid suffix. An empty CR
// does not repeat a command. No identity or mode is inferred from USB IDs.
static inline const char *wl_feed(WlElm *s, uint8_t b) {
    if (s->skip_lf && b == '\n') { s->skip_lf = false; return NULL; }
    s->skip_lf = false;
    if (s->monitor) {
        s->stop_tail = b != '\r';
        s->skip_lf = b == '\r';
        return wl_stop(s, "STOPPED");
    }
    if (s->stop_tail) {
        if (b == '\r') { s->stop_tail = false; s->skip_lf = true; }
        return NULL;
    }
    if (b != '\r') {
        if (s->invalid || s->used >= sizeof s->line - 1 || b < 32 || b > 126 || b == '>') {
            s->invalid = true;
        } else s->line[s->used++] = (char)b;
        return NULL;
    }
    s->line[s->used] = '\0';
    char command[sizeof s->line], echo[sizeof s->line + 2] = {0}, result[40];
    unsigned n = 0;
    for (unsigned i = 0; i < s->used; ++i) {
        char ch = s->line[i];
        if (ch != ' ') command[n++] = (ch >= 'a' && ch <= 'z') ? (char)(ch-'a'+'A') : ch;
    }
    command[n] = '\0';
    if (s->echo && s->used && !s->invalid)
        snprintf(echo, sizeof echo, "%s%s", s->line, s->lf ? "\r\n" : "\r");
    bool reject = s->invalid || !n;
    s->used = 0;
    s->invalid = false;
    const char *body = reject ? "?" : wl_execute(s, command, result);
    s->skip_lf = true;
    int len = snprintf(s->reply, sizeof s->reply, "%s%s%s%s", echo, body ? body : "",
                       body ? (s->lf ? "\r\n" : "\r") : "", body ? ">" : "");
    if (len < 0 || (size_t)len >= sizeof s->reply) {
        wl_init(s);
        return "?\r>";
    }
    return len ? s->reply : NULL;
}
