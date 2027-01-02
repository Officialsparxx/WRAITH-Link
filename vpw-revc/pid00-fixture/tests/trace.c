// SPDX-License-Identifier: GPL-3.0-or-later
// Host-only replay of supplied GPIO10 edge times in microseconds from SOF.
// This tests acceptance, not physical delivery or the behavior of a PCM.
#include <stdio.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include "../firmware/main/pid00.h"

static double events[1024];
static int n, pos;
static uint32_t now, begin, end;
static bool started, connected, disabled;
static uint32_t cycles(void) { return ++now; }
static bool line_high(void) {
    if (!started) return false;
    while (pos < n && events[pos] <= (double)(now-begin)) ++pos;
    return pos & 1;
}
static void lock_timing(void) {}
static void unlock_timing(void) {}
static void pump_init(uint32_t time, uint32_t ticks) { (void)time; (void)ticks; }
static void pump(uint32_t time) { (void)time; }
static bool sender_high(void) { return now >= end; }
static bool complete(void) { return now >= end + 2; }
static bool fire(unsigned width) {
    if (!connected || disabled || !complete()) abort();
    if (!started) { started = true; begin = now; }
    end = now + width;
    return true;
}
static void route_timer(void) { connected = true; }
static void inhibit(void) { disabled = true; connected = false; }

#include "../firmware/main/run.h"

int main(void) {
    while (n < 1024 && scanf("%lf", &events[n]) == 1) {
        if (!(events[n] >= 0.0) || (n && events[n] <= events[n-1])) return 3;
        ++n;
    }
    if (n == 1024 || !feof(stdin)) return 4;
    int result = run_once(1);
    if (connected || !disabled || fired > 25) return 5;
    printf("FIXTURE RESULT 1 1234ABCD %d %d %d %d %d %d %d %d %d ", result,
           fired, tx.seen, tx.changed, rx.edges, rx.started, rx.discarded, rx.crc_errors, max_gap_us);
    if (result == REPLY_OK) {
        for (unsigned i = 0; i < sizeof rx.data; ++i) printf("%02X", rx.data[i]);
    } else putchar('-');
    putchar('\n');
    return 0;
}
