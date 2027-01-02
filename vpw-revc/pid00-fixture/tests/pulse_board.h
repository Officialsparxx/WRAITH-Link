// SPDX-License-Identifier: GPL-3.0-or-later
// Stand-ins for board.h and sampler.h for a host build of the real pulse.c.
// 80 ticks/us, 0.5 us polling, 12.8 us/sample. No GPIO or device access.
#ifdef NDEBUG
#undef NDEBUG
#endif
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdbool.h>
#include <string.h>

#define ESP_ERROR_CHECK(x) assert((x) == 0)
#define pdMS_TO_TICKS(ms) (ms)
enum { ESP_OK=0, UART_NUM_0=0, ADC_CHANNEL_9=9, ADC_UNIT_1=0, ADC_TOP=4095,
       START_LIMIT=150, RATE=78125, BLOCK=64, TICKS=80, ADC_STEP=1024 };

typedef int adc_continuous_handle_t;
typedef struct { struct { unsigned data:12, channel:4, unit:1; } type2; } adc_digi_output_data_t;
typedef struct { unsigned size; void *conv_frame_buffer; } adc_continuous_evt_data_t;
typedef bool (*hook_t)(int, const adc_continuous_evt_data_t*, void*);
static int adc;
static hook_t handler;
static bool overrun, running, irq, routed, powered;
static unsigned total, kicks, idx, pos;
static uint32_t next_sample, interval, started, counter = 0xfff60000u;
static char input[64];
static const char *fault;
static adc_digi_output_data_t buf[BLOCK];
static bool is(const char *what) { return strcmp(what, fault) == 0; }

static void at_rest(void) { assert(!powered && !routed); }
static int uart_driver_install(int port, int n, int m, int len, void *q, int flags) {
    return (port || n != 256 || m || len || q || flags) ? 1 : 0;
}
static int uart_flush_input(int port) {
    assert(port == 0);
    snprintf(input, sizeof input, "DETACHED PULSE %08X\r", (unsigned)counter);
    if (is("tag")) input[15] = '4';
    if (is("truncated")) input[9] = 0;
    return is("flush");
}
static int uart_read_bytes(int port, uint8_t *v, int n, int timeout) {
    assert(!port && n == 1 && timeout == (pos ? 200 : 4000));
    if (is("unarmed") || !input[pos]) return 0;
    *v = (uint8_t)input[pos++];
    return 1;
}
static int uart_get_buffered_data_len(int port, size_t *left) {
    assert(!port);
    *left = is("extra");
    return 0;
}
static unsigned esp_rom_get_cpu_ticks_per_us(void) { return is("tick") ? 0 : TICKS; }
static bool setup_clocked(unsigned tick) { return tick == TICKS && !is("clock"); }
static bool make_adc(hook_t callback) { handler = callback; return !is("mux"); }
static int millivolts(unsigned code) { return is("cal") ? 0 : (int)code * 3 / 4; }
static int adc_continuous_start(int h) {
    assert(!h && !running && !irq && !routed && !powered && pos == strlen(input));
    running = true;
    interval = is("rate") ? 950 : ADC_STEP;
    next_sample = counter + interval;
    return 0;
}
static int adc_continuous_stop(int h) {
    assert(!h && running && !irq && !routed && !powered);
    running = false;
    return 0;
}
static void lock_timing(void) { assert(!irq); irq = true; }
static void unlock_timing(void) { assert(irq && !routed && !powered); irq = false; }
static bool sender_high(void) {
    return !(is("send") || (is("warm_send") && powered) || (is("release") && total));
}
static bool complete(void) {
    if (is("not_idle")) return false;
    if (total && is("hung")) return false;
    if (total && is("early")) return true;
    return !total || counter - started >= 202 * TICKS;
}
static void route_timer(void) { assert(!routed && !total && running); routed = true; }
static void pump_init(uint32_t t, uint32_t tick) {
    assert(routed && tick == TICKS && counter == t && !total && !powered);
    powered = true;
}
static void pump(uint32_t t) { assert(t == counter && powered && routed); ++kicks; }
static bool fire(unsigned us) {
    assert(irq && running && powered && routed && kicks && !total && us == 200);
    if (is("fire")) return false;
    started = counter;
    ++total;
    return true;
}
static void inhibit(void) { powered = routed = false; }

static uint32_t cycles(void) {
    static bool in_callback;
    if (in_callback) return counter;
    counter += 40;
    if (!running || is("no_adc")) return counter;
    if (is("late") && idx == 2000) counter += 45 * TICKS;
    if (is("stall") && total && counter - started == 40) counter += 250 * TICKS;
    if (is("postlost") && total) return counter;
    while ((int32_t)(counter - next_sample) >= 0) {
        unsigned raw = 28;
        if (is("baseline") && idx == 150) raw = 202;
        if (is("warm") && idx == 4500) raw = 210;
        if (is("overflow") && idx == 3300) overrun = true;
        if (is("postoverflow") && total && !powered) overrun = true;
        if (total && (next_sample - started) < 200 * TICKS && !is("missing"))
            raw = is("clip") ? 4095 : is("weak") ? 1530 : 3600;
        if (total && is("residual")) raw = 3600;
        unsigned at = idx++ % BLOCK;
        buf[at].type2.data = raw;
        buf[at].type2.unit = is("unit") && idx == 160;
        buf[at].type2.channel = (is("channel") && idx == 160) ? 1 : 9;
        next_sample += interval;
        if (at + 1 == BLOCK) {
            adc_continuous_evt_data_t evt = {sizeof buf, buf};
            if (is("short") && idx == 768) evt.size--;
            assert(!irq);
            in_callback = true;
            assert(!handler(0, &evt, NULL));
            in_callback = false;
        }
    }
    return counter;
}

void app_main(void);
int main(int argc, char **argv) {
    if (argc != 3) return 3;
    fault = argv[1];
    app_main();
    if (running || powered || routed || irq || total > 1 || total != (unsigned)(argv[2][0]-'0'))
        return 4;
    return 0;
}
