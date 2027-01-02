// SPDX-License-Identifier: GPL-3.0-or-later
// Host-only, no GPIO or serial access. Exercise the real scheduler, GPIO vetoes
// and response logic with a separate ideal timer and a scripted input.
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../firmware/main/pid00.h"

#define CHECK(x) do { if (!(x)) { fprintf(stderr, "%s:%d %s (%s)\n", __FILE__, __LINE__, #x, name); exit(1); } } while (0)

static const char *name;
enum { TICK = 160 };
static uint32_t now, start, wraps;
static int pulses, issued[26], length[26], fail_after, gap_at, skip_phase;
static int active_end, cutoff, start_at, events[640], total, pos, contention;
static int time_lost, max_active, timer_block, line_block, rise, fall, step, pre_mode;
static bool connected, locked, disabled, line_state, fail_timer;
static int elapsed(void) { return (int)((now - start) / TICK); }
static uint32_t cycles(void) {
    uint32_t prev = now;
    now += pulses ? step : 4 * TICK;
    if (pulses && gap_at >= 0 && elapsed() >= gap_at) {
        gap_at = -1;
        now += time_lost * TICK;
    }
    wraps += now < prev;
    return now;
}
static void pump_init(uint32_t first, uint32_t scale) { CHECK(connected && first == now && scale == TICK); }
static void pump(uint32_t at) { (void)at; CHECK(connected && !disabled); }
static bool complete(void) {
    return !fail_timer && (!pulses || (elapsed() >= active_end + 2 && pulses != timer_block));
}
static bool sender_high(void) {
    return line_block != pulses && (!pulses || elapsed() >= active_end);
}
static bool line_high(void) {
    if (!pulses) return pre_mode == 1 || (pre_mode == 2 && connected);
    int us = elapsed();
    if (us >= contention && us < contention + 36) return true;
    if (pulses != skip_phase && us >= issued[pulses - 1] + rise && us < active_end + fall) return true;
    while (pos < total && us >= events[pos]) { ++pos; line_state = !line_state; }
    return line_state;
}
static bool fire(unsigned width) {
    CHECK(locked && connected && !disabled && pulses < 25);
    CHECK(complete() && sender_high() && !line_high());
    if (pulses == fail_after) return false;
    if (!pulses) start = now;
    CHECK(width == 64 || width == 128 || width == 200);
    issued[pulses] = elapsed();
    length[pulses++] = (int)width;
    active_end = elapsed() + (int)width; // Hardware-released, independent of future cycles().
    if ((int)width > max_active) max_active = (int)width;
    return true;
}
static void lock_timing(void) { CHECK(!locked); locked = true; }
static void unlock_timing(void) { CHECK(locked && !connected && disabled); locked = false; }
static void route_timer(void) { CHECK(!connected && !pulses); connected = true; }
static void inhibit(void) {
    CHECK(connected);
    connected = false;
    disabled = true;
    cutoff = pulses ? elapsed() : 0;
}
#include "../firmware/main/run.h"

static int count;
static void setup(const char *label) {
    name = label;
    consumed = false;
    tx = (Tx){0};
    rx = (Rx){0};
    max_gap_us = fired = pulses = total = pos = active_end = max_active = 0;
    connected = locked = line_state = disabled = fail_timer = false;
    cutoff = fail_after = gap_at = skip_phase = timer_block = line_block = -1;
    rise = 3; fall = 6; step = TICK / 2; contention = 200000;
    pre_mode = 0; time_lost = 40;
    // Counter wrap lands in the middle of the outgoing query.
    start_at = 560000 + 2500;
    now = UINT32_MAX - (uint32_t)start_at * TICK;
    wraps = 0;
}
static const uint8_t answer[10] = {0x48,0x6b,0x10,0x41,0x00,0x08,0x10,0x80,0x00,0xbb};
static int frame(int t, const uint8_t *bytes, int n) {
    CHECK(total + 2 + n*8 <= (int)(sizeof events / sizeof events[0]));
    events[total++] = t;
    events[total++] = t += 200;
    for (int i = 0; i < n; ++i) {
        for (int bit = 7; bit >= 0; --bit) {
            bool one = (bytes[i] >> bit) & 1;
            bool active = (bit & 1) == 0;
            t += one == active ? 64 : 128;
            events[total++] = t;
        }
    }
    return t;
}
static void run(int expected, int sent) {
    int code = run_once(TICK);
    if (code != expected) fprintf(stderr, "Result %d expected %d, sent %d, phase %d, edges %d\n",
                                  code, expected, pulses, tx.phase, tx.seen);
    CHECK(code == expected && !connected && !locked && pulses == sent && fired == sent);
    if (sent) CHECK(disabled && cutoff >= 0 && max_active <= 200);
    if (code == REPLY_OK) CHECK(!memcmp(answer, rx.data, 10) && rx.edges >= 82);
    if (code == REPLY_OK || code == ECHO_ONLY) {
        CHECK(tx.seen == 50 && tx.phase == 49 && pulses == 25 && wraps == 1);
        CHECK(cutoff >= 4744 && cutoff <= 4770);
        total = 0;
        frame(0, (const uint8_t[]){0x68,0x6a,0xf1,0x01,0x00,0x17}, 6);
        CHECK(total == 50 && events[49] == 4744);
        for (int i = 0; i < 25; ++i) {
            CHECK(issued[i] >= events[2*i] && issued[i] <= events[2*i] + 4);
            CHECK(length[i] == events[2*i+1] - events[2*i]);
        }
    }
    CHECK(run_once(TICK) == INTEGRITY && pulses == sent);
    ++count;
}

int main(void) {
    setup("idle busy"); pre_mode=1; run(BUSY,0);
    setup("warmup busy"); pre_mode=2; run(BUSY,0);
    setup("no internal completion"); fail_timer=true; run(TIMER_ERROR,0);
    setup("unsafe resting latch"); line_block=0; run(TIMER_ERROR,0);
    setup("no echo"); skip_phase=1; run(NO_ECHO,1);
    setup("active too wide"); fall=22; rise=1; run(BAD_WIDTH,1);
    setup("entered a busy bus"); contention=255; run(CONFLICT,1);
    setup("raw high on start boundary"); contention=264; run(CONFLICT,1);
    setup("host polling stopped"); gap_at=48; time_lost=500; run(LATE,1);
    setup("receiver missed deadline"); gap_at=7000; run(LATE,25);
    setup("held high"); events[total++]=5500; run(STUCK,25);
    setup("quiet peer"); run(ECHO_ONLY,25);
    setup("verified reply"); frame(6000,answer,10); run(REPLY_OK,25);
    setup("too early"); frame(4900,answer,10); run(OTHER,25);
    setup("280 us from final falling edge"); frame(4750+280,answer,10); run(OTHER,25);
    setup("281 us from final falling edge"); frame(4750+281,answer,10); run(REPLY_OK,25);
    setup("299 us from final falling edge"); frame(4750+299,answer,10); run(REPLY_OK,25);
    setup("late response"); frame(119000,answer,10); run(INCOMPLETE,25);
    setup("short response"); frame(6500,answer,9); run(OTHER,25);
    setup("too many bytes"); uint8_t extra[11]; memcpy(extra,answer,10); extra[10]=1;
    frame(6500,extra,11); run(OTHER,25);
    setup("echo arriving again"); frame(6500,query,6); run(OTHER,25);
    uint8_t altered[10];
    for (int i = 0; i < 10; ++i) {
        setup("damaged reply"); memcpy(altered,answer,10); altered[i]^=2;
        frame(6500,altered,10); run(CRC_BAD,25);
    }
    for (int i = 0; i < 5; ++i) {
        setup("different address, service or PID"); memcpy(altered,answer,10); altered[i]^=1;
        altered[9]=j1850_crc(altered,9); frame(6500,altered,10); run(OTHER,25);
    }
    setup("interleaved traffic"); int t = frame(6500,query,6);
    t=frame(t+440,altered,10); frame(t+600,answer,10); run(REPLY_OK,25);
    CHECK(rx.discarded==2);
    for (int i=1; i<=25; ++i) {
        setup("timer cannot complete"); timer_block=i; run(TIMER_ERROR,i);
        setup("sender pad stuck"); line_block=i; run(TIMER_ERROR,i);
        setup("timer fails to arm"); fail_after=i-1; run(TIMER_ERROR,i-1);
        setup("missing rising edge"); skip_phase=i; run(i==1 ? NO_ECHO : CONFLICT,i);
    }
    for (int i=0; i<25; ++i) {
        setup("deadline on each active pulse"); total=0; frame(0,query,6);
        gap_at=events[2*i]+12; total=0; time_lost=1000; run(LATE,i+1);
        CHECK(active_end < cutoff); // model timer ended the pulse while CPU was late
    }
    for (int i=1; i<=14; ++i) {
        setup("rise and fall variation"); rise=i; fall=15-i;
        frame(8000,answer,10); run(REPLY_OK,25);
    }
    printf("%d cases passed. All paths single-shot, no output after release.\n",count);
    puts("50 request edges, 25 self-terminating active intervals, 4744 us nominal.");
    puts("Only related, complete, CRC-valid replies count. Hardware timing remains unmeasured.");
    return 0;
}
