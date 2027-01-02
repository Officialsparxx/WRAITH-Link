// SPDX-License-Identifier: GPL-3.0-or-later
// Single-use S3 RAM application. A timer-only image never routes RMT to a pad.
// No interactive byte forwarding, serial boot command or new request after use.
#include "board.h"
#include "idle.h"
#include "trace.h"
#define LABEL "CODES"
#define SELECT "RIVIERA CODES"

static void stop(const char *why) {
    printf(LABEL " STOP %s\n", why);
    fflush(stdout);
}

static bool exact(const char *line, unsigned timeout) {
    for (const char *p=line; *p; ++p) {
        uint8_t c;
        if (uart_read_bytes(UART_NUM_0, &c, 1, pdMS_TO_TICKS(p==line ? timeout : 100)) != 1 ||
            c != (uint8_t)*p) return false;
    }
    size_t extra = 0;
    return uart_get_buffered_data_len(UART_NUM_0, &extra) == ESP_OK && !extra;
}

static bool selected(unsigned tag) {
    char expected[64];
    int len = snprintf(expected, sizeof expected, SELECT " %08X\r", tag);
    if (len < 1 || len >= (int)sizeof expected || !exact(expected, 180000)) return false;
    if (!pins_inhibited() || line_high()) return false;
    int mv = idle_mv(false);
    if (mv < 0 || mv > 150 || !pins_inhibited() || line_high()) return false;
    // The tag and fresh counter associate this action with one live session.
    // They are not authentication. Only the host can check the setup.
    unsigned challenge = (unsigned)cycles();
    len = snprintf(expected, sizeof expected, "ONE MODE03 %08X %08X\r", tag, challenge);
    if (len < 1 || len >= (int)sizeof expected) return false;
    printf(LABEL " CHECK 1 %08X %08X %d\n", tag, challenge, mv);
    fflush(stdout);
    return exact(expected, 1500) && pins_inhibited() && !line_high() && complete();
}

static void report(unsigned tag, unsigned ticks, int result) {
    printf(LABEL " RESULT 1 %08X %d %d %d %d %d %d %d %d %d ", tag, result,
        fired, tx.seen, tx.changed, rx.edges, rx.started, rx.discarded, rx.crc_errors, max_gap_us);
    if (result == REPLY_OK) {
        for (unsigned i=0; i<sizeof rx.data; ++i) printf("%02X", (unsigned)rx.data[i]);
    } else putchar('-');
    putchar('\n');
    printf(LABEL " TRACE 1 %08X %u %u %u\n", tag, ticks, saved, dropped);
    for (unsigned i=0; i<saved; ++i)
        printf("E %u %u %u\n", i, (unsigned)observed[i].tick, (unsigned)observed[i].state);
    printf(LABEL " END 1 %08X %u\n", tag, (unsigned)pins_inhibited());
    fflush(stdout);
}

static bool spent;

void app_main(void) {
    if (spent) return;
    spent = true;
    at_rest();
    int mv = idle_mv(true);
    const unsigned ticks = esp_rom_get_cpu_ticks_per_us();
    if (mv < 0 || mv > 150 || (ticks != 80 && ticks != 160 && ticks != 240) || !pins_inhibited() || line_high()) {
        stop("startup");
        return;
    }
    if (!setup_clocked(ticks) || !complete() || !pins_inhibited()) {
        printf(LABEL " CLOCK %u %u %u %u\n", ticks, (unsigned)pulse_config(), (unsigned)complete(),
               (unsigned)pins_inhibited());
        stop("clock");
        return;
    }
    ESP_ERROR_CHECK(uart_driver_install(UART_NUM_0, 256, 0, 0, NULL, 0));
    ESP_ERROR_CHECK(uart_flush_input(UART_NUM_0));
    unsigned tag = (unsigned)cycles();
    printf(LABEL " READY 1 %08X %d\n", tag, mv);
    fflush(stdout);
    if (!selected(tag)) {
        stop("unarmed");
        return;
    }
    int result = run_once(ticks);
    inhibit();
    if (!pins_inhibited()) {
        at_rest();
        stop("inhibit");
        return;
    }
    if (result == REPLY_OK && (!consumed || fired != 21 || tx.seen != 42 ||
        tx.changed < RELEASE_US || tx.changed > RELEASE_US + MAX_EDGE_DELAY_US ||
        rx.edges != 90 || rx.discarded || rx.crc_errors || rx.started - tx.changed < MIN_GAP_US ||
        rx.high || previous || dropped || max_gap_us < 1 || max_gap_us > 24 || !complete()))
        result = INTEGRITY;
    report(tag, ticks, result);
}
