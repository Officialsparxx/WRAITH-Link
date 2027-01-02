// SPDX-License-Identifier: GPL-3.0-or-later
// Isolated diagnostic for the local GPIO10 divider. No frames or vehicle mode.
// Emit one hardware-timed 200 us pulse only after a matching detached arm.
// All reporting, allocation and conversion stay outside of the driven interval.
#include "board.h"
#include "sampler.h"

enum { POST_BLOCKS = 5, N = (POST_BLOCKS + 1) * BLOCK };
static volatile uint16_t samples[N];
static volatile uint32_t blocks, after, last_frame, max_raw, first_frame;
static volatile bool bad, capture;
static unsigned max_idle, tick;

static bool frame(adc_continuous_handle_t h, const adc_continuous_evt_data_t *e, void *arg) {
    (void)h; (void)arg;
    const uint32_t now = cycles();
    const uint32_t delta = now - last_frame;
    if (e->size != BLOCK * sizeof(adc_digi_output_data_t)) { bad = true; return false; }
    if (blocks && (delta < 400u * tick || delta > 1250u * tick)) bad = true;
    if (!blocks) first_frame = now;
    last_frame = now;
    if (after == POST_BLOCKS) return false;
    bool copying = capture;
    unsigned at = copying ? (after + 1) * BLOCK : 0;
    const adc_digi_output_data_t *p = (const adc_digi_output_data_t *)e->conv_frame_buffer;
    for (int i = 0; i < BLOCK; ++i) {
        if (p[i].type2.channel != ADC_CHANNEL_9 || p[i].type2.unit != ADC_UNIT_1) bad = true;
        unsigned raw = p[i].type2.data;
        if (!copying && blocks >= 2) {
            if (raw > max_idle) bad = true;
            if (raw > max_raw) max_raw = raw;
        }
        samples[at + i] = (uint16_t)raw;
    }
    if (copying) ++after;
    ++blocks;
    return false;
}

static bool arm(uint32_t tag) {
    char expected[48];
    int n = snprintf(expected, sizeof expected, "DETACHED PULSE %08X\r", (unsigned)tag);
    if (n <= 0 || n >= (int)sizeof expected || uart_flush_input(UART_NUM_0) != ESP_OK) return false;
    printf("PULSE READY 1 %08X\n", (unsigned)tag);
    fflush(stdout);
    for (int i = 0; i < n; ++i) {
        uint8_t c;
        if (uart_read_bytes(UART_NUM_0, &c, 1, pdMS_TO_TICKS(i ? 200 : 4000)) != 1 ||
            c != (uint8_t)expected[i]) return false;
    }
    size_t extra = 0;
    return uart_get_buffered_data_len(UART_NUM_0, &extra) == ESP_OK && !extra;
}

static bool take_pulse(void) {
    uint32_t start = cycles();
    // Check a quiet baseline and the measured ADC sample cadence before power-up.
    while (blocks < 18) {
        if (bad || overrun || !sender_high() || cycles()-start > 22000u*tick) return false;
    }
    uint32_t span = (last_frame - first_frame) / tick;
    if (blocks != 18 || span < 13500 || span > 14400 || !complete()) return false;
    route_timer();
    uint32_t last = start = cycles();
    pump_init(start, tick);
    bool ok = true;
    uint32_t target = blocks + 74; // about 60.6 ms of boost warmup
    while (blocks < target) {
        uint32_t t = cycles();
        if (t-start > 66000u*tick || t-last > 40u*tick || bad || overrun || !sender_high()) {
            ok = false;
            break;
        }
        pump(t);
        last = t;
    }
    lock_timing();
    if (ok && !bad && !overrun && sender_high() && complete() &&
        cycles()-last_frame < 100u*tick) {
        capture = true;
        start = cycles();
        ok = fire(200);
        while (ok && !complete()) {
            uint32_t t = cycles();
            if (t-start > 220u*tick) { ok = false; break; }
            pump(t);
        }
        uint32_t elapsed = (cycles()-start) / tick;
        if (elapsed < 200 || elapsed > 225 || !sender_high()) ok = false;
    } else ok = false;
    inhibit();
    unlock_timing();
    if (!ok) return false;
    // No drive operations or queue refill after this point.
    start = cycles();
    while (after < POST_BLOCKS) {
        if (bad || overrun || !sender_high() || cycles()-start > 6500u*tick) return false;
    }
    return !bad && !overrun && blocks == target + POST_BLOCKS;
}

void app_main(void) {
    at_rest();
    ESP_ERROR_CHECK(uart_driver_install(UART_NUM_0, 256, 0, 0, NULL, 0));
    tick = esp_rom_get_cpu_ticks_per_us();
    if (!tick || tick > 240 || !sender_high() || !setup_clocked(tick) || !make_adc(frame)) {
        puts("PULSE STOP preflight");
        fflush(stdout);
        return;
    }
    unsigned lo = 0, hi = ADC_TOP;
    while (lo+1 < hi) {
        unsigned mid = (lo+hi)/2;
        if (millivolts(mid) > START_LIMIT) hi = mid;
        else lo = mid;
    }
    max_idle = lo;
    uint32_t tag = cycles();
    if (!max_idle || max_idle >= 512 || !arm(tag)) {
        puts("PULSE STOP unarmed");
        fflush(stdout);
        return;
    }
    ESP_ERROR_CHECK(adc_continuous_start(adc));
    bool ok = take_pulse();
    inhibit();
    ESP_ERROR_CHECK(adc_continuous_stop(adc));
    if (!ok || bad || overrun) {
        printf("PULSE STOP capture %u %u %d %d\n", (unsigned)blocks, (unsigned)after, bad, overrun);
        fflush(stdout);
        return;
    }
    printf("PULSE BEGIN 1 %08X %d %d %d\n", (unsigned)tag, RATE, N, millivolts(max_raw));
    for (int i = 0; i < N; ++i) {
        unsigned raw = samples[i];
        printf("PULSE S %d %u %d\n", i, raw, millivolts(raw));
    }
    printf("PULSE END 1 %08X\n", (unsigned)tag);
    fflush(stdout);
}
