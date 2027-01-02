// SPDX-License-Identifier: GPL-3.0-or-later
// Host substitutions for the scope.c GPIO/ADC and time sources. No TX APIs.
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define CHECK(x) do { if (!(x)) { fprintf(stderr, "check failed at %d\n", __LINE__); exit(1); } } while (0)
#define ESP_ERROR_CHECK(x) CHECK((x) == 0)
enum { ESP_OK=0, ADC_CHANNEL_9=9, ADC_UNIT_1=0, ADC_TOP=4095,
       RATE=78125, BLOCK=64, TICKS=80, STEP=1024 };

typedef int adc_continuous_handle_t;
typedef struct { struct { unsigned data:12, channel:4, unit:1; } type2; } adc_digi_output_data_t;
typedef struct { unsigned size; } adc_continuous_evt_data_t;
typedef bool (*hook_t)(int, const adc_continuous_evt_data_t*, void*);
static int adc;
static hook_t handler;
static bool overrun, running, released, ready;
static unsigned offset, input_count, pos;
static uint16_t input[8192];
static uint32_t counter = 0xfff60000u;
static const char *fault;
static bool is(const char *what) { return strcmp(what, fault) == 0; }

static void at_rest(void) { CHECK(!running && !ready); ready = true; }
static unsigned esp_rom_get_cpu_ticks_per_us(void) { return is("clock") ? 0 : TICKS; }
static bool sender_high(void) { return !is("send") && !(is("late_send") && pos > 800); }
static uint32_t cycles(void) { return counter; }
static bool make_adc(hook_t cb) { handler = cb; return !is("mux"); }
static int millivolts(unsigned code) { return is("cal") ? 0 : (int)code * 3 / 4; }
static int adc_continuous_start(int h) {
    CHECK(!h && !running && ready && !released);
    running = true;
    return 0;
}
static int adc_continuous_read(int h, uint8_t *data, unsigned n, uint32_t *bytes, unsigned ms) {
    CHECK(!h && running && n == BLOCK * sizeof(adc_digi_output_data_t) && ms >= 20);
    if (is("timeout")) return 1;
    adc_digi_output_data_t *out = (adc_digi_output_data_t *)data;
    for (int i = 0; i < BLOCK; ++i, ++pos) {
        unsigned index = pos - 2*BLOCK - offset;
        unsigned code = index < input_count ? input[index] : 28;
        if (pos < 2*BLOCK) code = 3399; // ensure the pipeline startup is discarded
        out[i].type2.data = code;
        out[i].type2.channel = (is("channel") && pos == 520) ? 1 : 9;
        out[i].type2.unit = is("unit") && pos == 520;
    }
    if (is("overflow") && pos >= 1024) overrun = true;
    if (is("stall") && pos == 512) counter += 500*TICKS;
    counter += BLOCK * (is("wrong_rate") ? 900 : STEP);
    adc_continuous_evt_data_t e = {is("bad_frame") ? n-4 : n};
    if (!is("no_callback")) CHECK(!handler(h, &e, NULL));
    *bytes = is("short") ? n-4 : n;
    return 0;
}
static int adc_continuous_stop(int h) { CHECK(!h && running); running = false; return 0; }
static int adc_continuous_deinit(int h) { CHECK(!h && ready && !running); released = true; return 0; }
void app_main(void);
int main(int argc, char **argv) {
    if (argc != 3) return 3;
    fault = argv[1];
    offset = (unsigned)strtoul(argv[2], NULL, 10);
    unsigned v;
    while (scanf("%u", &v) == 1) {
        CHECK(v <= 4095 && input_count < sizeof input / sizeof input[0]);
        input[input_count++] = (uint16_t)v;
    }
    app_main();
    CHECK(ready && !running && (!pos || released));
    return 0;
}
