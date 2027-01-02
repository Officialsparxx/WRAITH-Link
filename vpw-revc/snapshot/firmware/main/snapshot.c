// SPDX-License-Identifier: GPL-3.0-or-later
// Key-on, engine-off diagnostic snapshot. Bounded plan, no host-supplied
// request bytes, no automatic continuation without a host check for each slot.
#include "board.h"
#include "idle.h"
#include "trace.h"

static uint32_t attempted;
static bool spent;

static void stop(const char *why) {
    // Only reachable with RMT inhibited. Do not reconfigure an uninitialized timer.
    printf("SNAP STOP %s\n", why);
    fflush(stdout);
}

static bool receive_exact(const char *a, const char *b, unsigned timeout, bool *second) {
    bool match_a = true, match_b = b != NULL;
    for (unsigned i = 0; a[i]; ++i) {
        uint8_t ch;
        if (uart_read_bytes(UART_NUM_0, &ch, 1, pdMS_TO_TICKS(i ? 100 : timeout)) != 1)
            return false;
        match_a = match_a && ch == (uint8_t)a[i];
        match_b = match_b && ch == (uint8_t)b[i];
        if (!match_a && !match_b) return false;
    }
    size_t extra = 0;
    if (uart_get_buffered_data_len(UART_NUM_0, &extra) != ESP_OK || extra) return false;
    if (second) *second = match_b;
    return true;
}

static unsigned select_plan(unsigned tag) {
    char small[48], full[48];
    int a = snprintf(small, sizeof small, "RIVIERA SNAP %08X 03\r", tag);
    int b = snprintf(full, sizeof full, "RIVIERA SNAP %08X 17\r", tag);
    bool all = false;
    if (a <= 0 || a != b || a >= (int)sizeof small ||
        !receive_exact(small, full, 180000, &all)) return 0;
    return all ? FULL_COUNT : SHORT_COUNT;
}

static bool step_ready(unsigned tag) {
    char buf[64];
    int n = snprintf(buf, sizeof buf, "CHECK %08X %u\r", tag, slot + 1);
    if (n < 1 || n >= (int)sizeof buf || !receive_exact(buf, NULL, 5000, NULL)) return false;
    if (!pins_inhibited() || !complete() || line_high()) return false;
    int mv = idle_mv(false);
    if (mv < 0 || mv > 150 || !pins_inhibited() || !complete() || line_high()) return false;
    unsigned challenge = (unsigned)cycles();
    n = snprintf(buf, sizeof buf, "READ %08X %u %08X\r", tag, slot + 1, challenge);
    if (n < 1 || n >= (int)sizeof buf) return false;
    printf("SNAP CHECK 1 %08X %u %02X %08X %d\n",
           tag, slot + 1, (unsigned)query[4], challenge, mv);
    fflush(stdout);
    return receive_exact(buf, NULL, 1500, NULL) && pins_inhibited() &&
        complete() && !line_high();
}

static int run_slot(unsigned ticks) {
    if (slot >= FULL_COUNT || attempted != ((UINT32_C(1) << slot) - 1) || !plan_valid())
        return INTEGRITY;
    // Reserve before doing anything with the transmitter, even on abort.
    attempted |= UINT32_C(1) << slot;
    saved = dropped = previous = 0;
    tx = (Tx){0};
    rx = (Rx){0};
    fired = max_gap_us = 0;
    consumed = false;  // The shared single-request scheduler belongs to this reserved slot.
    int code = run_once(ticks);
    inhibit();
    if (code == REPLY_OK && (!consumed || fired != 25 || tx.seen != 50 ||
        tx.changed < RELEASE_US || tx.changed > RELEASE_US + MAX_EDGE_DELAY_US ||
        rx.edges != plan[slot].reply_bytes * 8 + 2 || rx.discarded || rx.crc_errors ||
        rx.started - tx.changed < MIN_GAP_US || rx.high || previous || dropped ||
        max_gap_us < 1 || max_gap_us > 24 || !complete() || line_high()))
        return INTEGRITY;
    return code;
}

static void report(unsigned tag, unsigned ticks, int code) {
    printf("SNAP RESULT 1 %08X %u %02X %d %d %d %d %d %d %d %d %d ",
           tag, slot + 1, (unsigned)query[4], code, fired, tx.seen, tx.changed, rx.edges,
           rx.started, rx.discarded, rx.crc_errors, max_gap_us);
    if (code == REPLY_OK) {
        for (int j = 0; j < plan[slot].reply_bytes; ++j) printf("%02X", (unsigned)rx.data[j]);
    } else putchar('-');
    putchar('\n');
    printf("SNAP TRACE 1 %08X %u %u %u %u\n", tag, slot + 1, ticks, saved, dropped);
    for (unsigned j = 0; j < saved; ++j)
        printf("E %u %u %u\n", j, (unsigned)observed[j].tick, (unsigned)observed[j].state);
    printf("SNAP END 1 %08X %u %u\n", tag, slot + 1, (unsigned)pins_inhibited());
    fflush(stdout);
}

void app_main(void) {
    if (spent) return;
    spent = true;
    at_rest();
    int mv = idle_mv(true);
    unsigned ticks = esp_rom_get_cpu_ticks_per_us();
    if (mv < 0 || mv > 150 || (ticks != 80 && ticks != 160 && ticks != 240) ||
        !pins_inhibited() || line_high() || !plan_valid()) {
        stop("startup");
        return;
    }
    if (!setup_clocked(ticks) || !complete() || !pins_inhibited()) {
        stop("clock");
        return;
    }
    ESP_ERROR_CHECK(uart_driver_install(UART_NUM_0, 256, 0, 0, NULL, 0));
    ESP_ERROR_CHECK(uart_flush_input(UART_NUM_0));
    unsigned tag = (unsigned)cycles();
    printf("SNAP READY 1 %08X %d\n", tag, mv);
    fflush(stdout);
    unsigned limit = select_plan(tag);
    if (!limit || !pins_inhibited() || line_high()) {
        stop("unarmed");
        return;
    }
    printf("SNAP PLAN 1 %08X %u\n", tag, limit);
    fflush(stdout);
    for (slot = 0; slot < limit; ++slot) {
        if (!step_ready(tag)) {
            stop("unarmed");
            return;
        }
        int result = run_slot(ticks);
        if (!pins_inhibited()) {
            at_rest();
            stop("inhibit");
            return;
        }
        report(tag, ticks, result);
        if (result != REPLY_OK || !pins_inhibited()) {
            stop("exchange");
            return;
        }
        if ((query[4] == 0x0C && (rx.data[5] || rx.data[6])) ||
            (query[4] == 0x0D && rx.data[5])) {
            stop("motion");
            return;
        }
    }
    printf("SNAP DONE 1 %08X %u %u\n", tag, limit, (unsigned)pins_inhibited());
    fflush(stdout);
}
