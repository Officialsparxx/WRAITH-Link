// SPDX-License-Identifier: GPL-3.0-or-later
// A single passive ADC window. No RMT, TX path, pump code or serial commands.
// GPIO10 only, no pulls. Record the first two consecutive samples >=800 mV.
// Exact trigger position is defined in samples, not UART arrival time.
#define PASSIVE_INPUT_ONLY 1
#include "board.h"
#include "sampler.h"

enum { WINDOW = 2048, HISTORY = 128, TRIGGER_MV = 800, WAIT = 30 * RATE };
static uint16_t raw[WINDOW];
static unsigned read_count, trigger, threshold, peak, ticks;
static volatile unsigned frames, prev, first, bad;

static bool observe(adc_continuous_handle_t h, const adc_continuous_evt_data_t *e, void *arg) {
    (void)h; (void)arg;
    uint32_t now = cycles(), elapsed = now - prev;
    if (e->size != BLOCK * sizeof(adc_digi_output_data_t)) bad = 1;
    if (frames && (elapsed < 400u * ticks || elapsed > 1250u * ticks)) bad = 2;
    if (!frames) first = now;
    if (frames && (frames % 16) == 0) {
        unsigned span = (now - first) / ticks;
        if (span < 12700u || span > 13500u) bad = 3;
        first = now;
    }
    prev = now;
    ++frames;
    return false;
}

static bool watch(void) {
    bool above = false;
    unsigned discarded = 0;
    for (;;) {
        adc_digi_output_data_t block[BLOCK];
        uint32_t bytes = 0;
        if (adc_continuous_read(adc, (uint8_t *)block, sizeof block, &bytes, 60) != ESP_OK ||
            bytes != sizeof block || overrun || bad || !sender_high()) return false;
        for (int i = 0; i < BLOCK; ++i) {
            if (block[i].type2.channel != ADC_CHANNEL_9 || block[i].type2.unit != ADC_UNIT_1)
                return false;
            if (discarded < 2 * BLOCK) { ++discarded; continue; }
            unsigned value = block[i].type2.data;
            raw[read_count % WINDOW] = (uint16_t)value;
            ++read_count;
            if (value > peak) peak = value;
            // Even on a continuously high input retain a well-defined history.
            if (!trigger && above && value >= threshold && read_count >= HISTORY + 2)
                trigger = read_count - 2;  // index of first member of the pair
            above = value >= threshold;
            if (trigger ? read_count == trigger + WINDOW - HISTORY : read_count == WAIT)
                return frames >= 17;
        }
    }
}

void app_main(void) {
    at_rest();
    ticks = esp_rom_get_cpu_ticks_per_us();
    if (!ticks || ticks > 240 || !sender_high() || !make_adc(observe)) {
        puts("SCOPE STOP preflight");
        fflush(stdout);
        return;
    }
    unsigned lo = 0, hi = ADC_TOP;
    while (lo+1 < hi) {
        unsigned mid = (lo+hi)/2;
        if (millivolts(mid) >= TRIGGER_MV) hi = mid;
        else lo = mid;
    }
    threshold = hi;
    if (hi >= ADC_TOP || millivolts(hi) < TRIGGER_MV || millivolts(hi-1) >= TRIGGER_MV) {
        puts("SCOPE STOP calibration");
        fflush(stdout);
        return;
    }
    unsigned tag = cycles();
    printf("SCOPE READY 1 %08X %d %u %d\n", tag, RATE, threshold, WAIT);
    fflush(stdout);
    ESP_ERROR_CHECK(adc_continuous_start(adc));
    bool ok = watch();
    ESP_ERROR_CHECK(adc_continuous_stop(adc));
    ESP_ERROR_CHECK(adc_continuous_deinit(adc));
    if (!ok || !sender_high() || overrun || bad) {
        printf("SCOPE STOP acquisition %u %u %d\n", read_count, bad, overrun);
        fflush(stdout);
        return;
    }
    if (!trigger) {
        printf("SCOPE QUIET 1 %08X %u %u %d\n", tag, read_count, peak, millivolts(peak));
    } else {
        printf("SCOPE WINDOW 1 %08X %u %u %d\n", tag, trigger, read_count, WINDOW);
        unsigned offset = read_count % WINDOW;
        for (unsigned i = 0; i < WINDOW; ++i) {
            unsigned v = raw[(offset + i) % WINDOW];
            printf("SCOPE S %u %u %d\n", i, v, millivolts(v));
        }
    }
    printf("SCOPE END 1 %08X\n", tag);
    fflush(stdout);
}
