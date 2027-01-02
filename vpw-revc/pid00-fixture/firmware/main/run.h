// SPDX-License-Identifier: GPL-3.0-or-later
// Only the app's one-shot arm path can call this sequence. Host tests replace
// the low-level functions (clock, pin levels and RMT) with bounded stubs.
#pragma once
#include "pid00.h"

static Tx tx;
static Rx rx;
static int fired, max_gap_us;
static bool consumed;
static uint32_t origin;

static int send_once(uint32_t ticks) {
    int code = tx_init(&tx, line_high());
    if (code) return code;
    if (!complete() || !sender_high()) return TIMER_ERROR;
    origin = cycles();
    if (line_high()) return BUSY;
    if (!fire(200)) return TIMER_ERROR;
    fired = 1;
    for (;;) {
        uint32_t now = cycles();
        int us = (int)((now - origin) / ticks);
        if (us - tx.last > max_gap_us) max_gap_us = us - tx.last;
        int before = tx.phase;
        code = tx_step(&tx, us, line_high());
        if (code) {
            if (code == ECHO_COMPLETE && (!complete() || !sender_high())) return TIMER_ERROR;
            return code;
        }
        if (tx.phase != before && !(tx.phase & 1)) {
            if (!complete() || !sender_high()) return TIMER_ERROR;
            if (line_high()) return CONFLICT;
            if (cycles() - origin > (uint32_t)(tx.at + 5) * ticks) return LATE;
            if (!fire((unsigned)phase_width(tx.phase))) return TIMER_ERROR;
            ++fired;
        }
        pump(now);
    }
}

static int run_once(uint32_t ticks) {
    if (consumed) return INTEGRITY;
    consumed = true;
    if (!ticks || ticks > 240) return TIMER_ERROR;
    // First a passive interval. Do not energize the pump on observed activity.
    uint32_t last = cycles(), begin = last;
    while (last - begin < 500000u * ticks) {
        uint32_t now = cycles();
        if (now - last > 24u * ticks) return LATE;
        if (line_high()) return BUSY;
        if (!sender_high()) return TIMER_ERROR;
        last = now;
    }
    if (!complete()) return TIMER_ERROR;
    route_timer();
    begin = last = cycles();
    pump_init(begin, ticks);
    int code = RUNNING;
    while (last - begin < 60000u * ticks) {
        uint32_t now = cycles();
        if (now - last > 24u * ticks) { code = LATE; break; }
        if (line_high()) { code = BUSY; break; }
        if (!sender_high()) { code = TIMER_ERROR; break; }
        pump(now);
        last = now;
    }
    if (!code) {
        lock_timing();
        code = send_once(ticks);
        inhibit();
        unlock_timing();
    } else {
        inhibit();
    }
    if (code != ECHO_COMPLETE) return code;
    // Both pump pins are low and GPIO9 is on the high GPIO latch again.
    // The reply interval has no path back to a drive operation.
    rx = (Rx){.last = tx.last, .changed = tx.changed};
    do {
        int us = (int)((cycles() - origin) / ticks);
        if (us - rx.last > max_gap_us) max_gap_us = us - rx.last;
        code = rx_step(&rx, us, line_high());
    } while (code == RUNNING);
    return code;
}
