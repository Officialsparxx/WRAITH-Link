// The real listen.c on a PC. Edge times come from standard input, in nanoseconds: the line flips at each one. Time only moves when it is looked at.
#include <setjmp.h>
#include <stdarg.h>
#include <stdlib.h>
#include "stubs.h"
int uart_tx_chars(int, const char *, uint32_t);
#include "../firmware/main/listen.c"
static jmp_buf over; static uint64_t cycles, end_at; static double *edge; static size_t n_edges, at; static int up_now, ready;
static void fail(const char *w) { printf("FAIL %s\n", w); exit(1); }
// Model the S3 driver before ESP-IDF 3df7023. The ADC input stays selected
// until it is explicitly disconnected, even if the pin becomes a GPIO.
static int selected, samples, cal_deleted, unit_deleted;
// The chip's 1.1 V reference starts out tied to the ADC input, and can only be untied while the settings bus is on.
static int tied = 1, bus;
void regi2c_saradc_enable(void) { ++bus; }
void regi2c_saradc_disable(void) { if (--bus < 0) fail("the settings bus was turned off twice"); }
void bootloader_random_disable(void) { if (bus) tied = 0; }
void adc_oneshot_ll_disable_channel(int unit) {
    if (unit != ADC_UNIT_1) fail("wrong ADC released");
    selected = 0;
}
esp_err_t adc_cali_delete_scheme_curve_fitting(int cal) {
    if (cal != 1 || cal_deleted || selected || samples != 64) fail("calibration cleanup");
    cal_deleted = 1;
    return 0;
}
esp_err_t adc_oneshot_del_unit(int unit) {
    if (unit != 1 || unit_deleted || selected || !cal_deleted) fail("unit cleanup");
    unit_deleted = 1;
    return 0;
}
static void guard(int pin) { if (ready && (pin == 5 || pin == 9 || pin == 15)) fail("a sending pin was touched after the start"); }
esp_err_t gpio_set_level(int pin, int v) { guard(pin); if ((pin == 9) != v) fail("a sending pin was set the wrong way"); return 0; }
esp_err_t gpio_config(const gpio_config_t *c) {
    if (c->pin_bit_mask & (1ULL << 10)) {
        if (c->mode != GPIO_MODE_INPUT || selected || !unit_deleted) fail("GPIO10 used before ADC release");
    }
    for (int i = 0; i < 49; ++i) if (c->pin_bit_mask >> i & 1) guard(i);
    return 0;
}
int gpio_get_level(int p) { (void)p; return 0; }
void reg_write(int r, uint32_t v) { (void)r; (void)v; fail("listen.c wrote to a pin"); }
uint32_t reg_read(int r) { if (r != GPIO_IN_REG) fail("unexpected register"); ready = 1; while (at < n_edges && edge[at] * .16 <= (double)cycles) { up_now ^= 1; ++at; } return up_now ? 1u << 10 : 0; }
uint32_t esp_cpu_get_cycle_count(void) { cycles += 60; if (cycles > end_at) longjmp(over, 1); return (uint32_t)cycles; }
uint32_t esp_rom_get_cpu_ticks_per_us(void) { return 160; }
void vTaskDelay(int ms) { (void)ms; }
esp_err_t adc_oneshot_config_channel(int a, int c, const adc_oneshot_chan_cfg_t *k) { (void)a; (void)c; (void)k; return 0; }
esp_err_t adc_oneshot_read(int a, int c, int *raw) {
    if (a != 1 || c != ADC_CHANNEL_9 || unit_deleted || selected) fail("ADC pin held across reads");
    if (tied || bus) fail("the ADC was used with the 1.1 V reference still tied to it");
    selected = 1;
    ++samples;
    *raw = 7;
    return 0;
}
esp_err_t adc_cali_raw_to_voltage(int c, int raw, int *mv) { (void)c; *mv = raw; return 0; }
// 115200 baud: 128 characters of room, drained at 11.52 per millisecond
int uart_tx_chars(int u, const char *t, uint32_t n) { static double full; static uint64_t last; (void)u; full -= (double)(cycles - last) / 160e3 * 11.52; last = cycles; if (full < 0) full = 0; if (full + n > 128) return 0; full += n; printf("%.*s", (int)n, t); return (int)n; }
int main(void) {
    size_t room = 1 << 16; edge = malloc(room * sizeof *edge); double x;
    while (scanf("%lf", &x) == 1) { if (n_edges == room) edge = realloc(edge, (room *= 2) * sizeof *edge); edge[n_edges++] = x; }
    end_at = (uint64_t)(edge[--n_edges] * .16); // the last number is when to stop
    if (!setjmp(over)) app_main();
    if (!unit_deleted || selected) fail("ADC still attached during capture");
    puts("PASS"); return 0;
}
