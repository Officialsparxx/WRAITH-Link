// The real pump.c, compiled for this PC against a pretend ESP. Time only moves when the program looks at the clock.
#include <setjmp.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include "stubs.h"
#include "../firmware/main/pump.c"

static jmp_buf over;
static uint64_t cycles, step;               // 160 MHz clock, and how far it moves per look
static int out_on[49], level[49], up[49], down[49];
static const char *keys;                    // what the computer sends before the pump starts
static double keep_until_s, stop_at_s, line_high_at_s; // while the pump runs
static int touching, r13 = 1, grounded = 1; static double line_v; static int blue = 1, odd; // the pretend circuit
static uint64_t began, last_edge, edges, both_high, send_low, gap_max, gap_min, high_since, last_keep;
static int running;
// the line answering pin 9 during the self-test
static double rise_us = 4.3, fall_us = 1.4;
static int path = 1, q3_dead, q2_dead, sticky, car, line, may_send; static uint64_t sent_at, pump_at;

static double seconds(void) { return running ? (double)(cycles - began) / 160e6 : 0; }
static void fail(const char *what) { printf("FAIL %s\n", what); exit(1); }
static void look(void) {
    if (out_on[9] && !level[9]) { ++send_low; if (!may_send && (running || level[5] || level[15])) fail("pin 9 was low while the pump ran"); }
    if (level[5] && level[15]) ++both_high;
}
esp_err_t gpio_set_level(int pin, int v) { if (pin == 9 && level[9] != v) sent_at = cycles; level[pin] = v; look(); return 0; }
esp_err_t gpio_config(const gpio_config_t *c) {
    for (int i = 0; i < 49; ++i) if (c->pin_bit_mask >> i & 1) { out_on[i] = c->mode == GPIO_MODE_OUTPUT; up[i] = down[i] = 0; }
    look(); return 0;
}
esp_err_t gpio_pullup_en(int p) { up[p] = 1; return 0; }
esp_err_t gpio_pullup_dis(int p) { up[p] = 0; return 0; }
esp_err_t gpio_pulldown_en(int p) { down[p] = 1; return 0; }
esp_err_t gpio_pulldown_dis(int p) { down[p] = 0; return 0; }
void reg_write(int reg, uint32_t mask) {
    const int on = reg == GPIO_OUT_W1TS_REG;
    if (mask & 1u << 9) {
        if (!may_send) fail("pin 9 was driven outside the self-test");
        if (level[9] != on) sent_at = cycles;
        level[9] = on; look(); mask &= ~(1u << 9);
    }
    if (mask & ~(1u << 5 | 1u << 15)) fail("the pump loop touched another pin");
    if (mask) pump_at = cycles;
    for (int p = 5; p <= 15; p += 10) if (mask >> p & 1) {
        if (!out_on[p]) fail("pump pin is not an output");
        if (on && !level[p]) {
            if (!running) { running = 1; began = cycles; last_edge = 0; }
            if (last_edge) { const uint64_t g = cycles - last_edge; if (g > gap_max) gap_max = g; if (g < gap_min) gap_min = g; }
            last_edge = cycles; ++edges;
        }
        level[p] = on;
    }
    look();
}
uint32_t reg_read(int reg) {
    if (reg != GPIO_IN_REG) fail("unexpected register");
    const int want = !level[9], charged = running && cycles - pump_at < 160 * 200 && cycles - began > 160 * 5000;
    if (cycles - sent_at >= (uint64_t)((want ? rise_us : fall_us) * 160)) line = want && charged && !q2_dead;
    if (sticky && charged && want) sticky = 2;
    if (may_send && ((q3_dead && charged) || sticky == 2 || (car && cycles / 16000 % 7 == 0) || line)) return 1u << 10;
    const int high = line_high_at_s >= 0 && seconds() >= line_high_at_s;
    if (high && !high_since) high_since = cycles;
    return high ? 1u << 10 : 0;
}
uint32_t esp_cpu_get_cycle_count(void) { cycles += step; return (uint32_t)cycles; }
uint32_t esp_rom_get_cpu_ticks_per_us(void) { return 160; }
void esp_rom_delay_us(uint32_t us) { cycles += us * 160ull; }
void vTaskDelay(int ms) { cycles += (uint64_t)ms * 160000; }
esp_err_t adc_oneshot_config_channel(int a, int ch, const adc_oneshot_chan_cfg_t *c) { (void)a; (void)c; out_on[ch + 1] = up[ch + 1] = down[ch + 1] = 0; return 0; }
// The chip's 1.1 V reference, as the real ESP starts: tied to the ADC input until the program unties it.
static int tied = 1, bus;
void regi2c_saradc_enable(void) { ++bus; }
void regi2c_saradc_disable(void) { if (--bus < 0) fail("the settings bus was turned off twice"); }
void bootloader_random_disable(void) { if (bus) tied = 0; }
// Simple divider math for the pins being measured. test_limits.py does the same thing with the full simulated circuit.
static double volts(int p, int adc) {
    double g = 1e-9, i = 0;                 // conductance and current into the joint
    if (adc && tied) { g += 1 / 8.2e3; i += 1.07 / 8.2e3; } // what the real pins 4 and 10 showed
    if (p == 10 && blue) {
        if (touching) { g += 1 / 680.; i += (out_on[9] ? 3.3 : r13 ? 2.6 : .3) / 680.; }
        else if (grounded) g += 1 / 10680.;
        if (line_v) { g += 1 / 14700.; i += line_v / 14700.; }
        else if (path && may_send && out_on[9] && !level[9]) { g += 1 / 14700.; i += .8 / 14700.; }
    } else if (p == 10 && odd) { g += 1 / 43.8e3; i += 1.07 / 43.8e3; } // what the real pin 10 read with nothing on it
    if (p == 9) {
        g += 1 / 100e3; i += 2.9 / 100e3;   // R5, from PUMP at rest
        if (r13) { g += 1 / 2200.; i += 3.3 / 2200.; }
        if (touching) g += 1 / 10e3;
    }
    if (up[p]) { g += 1 / 45e3; i += 3.3 / 45e3; }
    if (down[p]) g += 1 / 45e3;
    return i / g;
}
int gpio_get_level(int p) { return volts(p, 0) > 1.65; }
// The S3 oneshot driver can leave the previous pad attached between reads.
static int selected;
void adc_oneshot_ll_disable_channel(int unit) {
    if (unit != ADC_UNIT_1) fail("wrong ADC released");
    selected = 0;
}
esp_err_t adc_oneshot_read(int a, int ch, int *raw) {
    if (a != 1 || selected) fail("ADC pin held across reads");
    selected = 1;
    *raw = (int)(volts(ch + 1, 1) * 1000);
    return 0;
}
esp_err_t adc_cali_raw_to_voltage(int c, int raw, int *mv) { (void)c; *mv = raw; return 0; }
int uart_read_bytes(int u, uint8_t *key, int n, int wait) {
    (void)u; (void)n;
    if (wait) { // a dot means nothing was typed for that long
        running = 0; if (!*keys) longjmp(over, 1);
        if (*keys == '.') { ++keys; cycles += 50 * 160000ull; return 0; }
        *key = (uint8_t)*keys++; return 1;
    }
    if (stop_at_s >= 0 && seconds() >= stop_at_s) { *key = 's'; return 1; }
    if (seconds() < keep_until_s && cycles - last_keep > 40000000) { last_keep = cycles; *key = 'k'; return 1; }
    return 0;
}
static void go(const char *title, int clock, const char *send, double keep, double stop, double line, int touch, int have_r13, int ground) {
    step = clock; cycles = 1; edges = both_high = send_low = gap_max = high_since = last_keep = 0; gap_min = ~0ull; running = 0;
    for (int i = 0; i < 49; ++i) out_on[i] = level[i] = up[i] = down[i] = 0;
    keys = send; keep_until_s = keep; stop_at_s = stop; line_high_at_s = line; touching = touch; r13 = have_r13; grounded = ground;
    tied = 1; bus = 0;
    may_send = !!strchr(send, 't'); passed = false; line = 0; sent_at = pump_at = 0;
    printf("CASE %s\n", title);
    if (!setjmp(over)) app_main();
    if (!!send_low != (strchr(send, '0') || (strchr(send, 't') && !blue_off && strcmp(title, "self-test, joints bad")))) fail("pin 9 went low outside the Q3 check, or never did inside it");
    if (selected) fail("ADC channel was left enabled");
    if (tied || bus) fail("the ADC was used with the 1.1 V reference still tied to it");
    if (both_high) fail("both pump pins were high together");
    if (level[5] || level[15]) fail("a pump pin was left high");
    if (!out_on[9] || !level[9]) fail("pin 9 was not left high");
    if (edges) printf("  %llu pulses, %.2f to %.2f us apart, ran %.3f s", (unsigned long long)edges, gap_min / 160., gap_max / 160., (last_edge - began) / 160e6);
    if (high_since) printf(", stopped %.0f us after the line went high", (double)(last_edge - high_since) / 160);
    puts(edges ? "" : "  the pump never ran");
}
int main(void) {
    go("normal run, stopped from the keyboard", 37, "cg", 1e9, 2, -1, 0, 1, 1);
    go("window closed while running", 37, "cg", 1, -1, -1, 0, 1, 1);
    go("left running", 1400, "g", 1e9, -1, -1, 0, 1, 1);
    go("line goes high while running", 37, "g", 1e9, -1, .5, 0, 1, 1);
    go("R13 missing", 37, "cg", 1e9, 2, -1, 0, 0, 1);
    go("joints touching", 37, "cg", 1e9, 2, -1, 1, 1, 1);
    go("joints touching, R13 missing", 37, "cg", 1e9, 2, -1, 1, 0, 1);
    go("R11 or R14 open", 37, "cg", 1e9, 2, -1, 0, 1, 0);
    go("R13 missing, told to go ahead", 37, "cn", 1e9, 1, -1, 0, 0, 1);
    go("joints touching, told to go ahead", 37, "cn", 1e9, 1, -1, 1, 0, 1);
    go("R11 or R14 open, told to go ahead", 37, "n", 1e9, 1, -1, 0, 0, 0);
    line_v = 1.42; go("data line touching VIN+", 37, "cn", 1e9, 1, -1, 0, 0, 1); line_v = 0;
    go("Q3 check", 37, "c0k.k.k1", 1e9, 1, -1, 0, 1, 1);
    go("Q3 check, window closed", 37, "0k..............................................................", 1e9, 1, -1, 0, 1, 1);
    go("Q3 check, then the pump", 37, "0k1g", 1e9, 1, -1, 0, 1, 1);
    blue = 0; go("blue wire off", 37, "cg", 1e9, 1, -1, 0, 1, 1); go("blue wire off, R13 missing", 37, "cgn", 1e9, 1, -1, 1, 0, 1);
    odd = 1; go("blue wire off, as on the real one", 37, "cgn", 1e9, 1, -1, 0, 0, 1); odd = 0; blue = 1;
    go("self-test", 23, "cth", 1e9, 3, -1, 0, 1, 1);
    go("self-test, window closed during the hold", 23, "th", .5, -1, -1, 0, 1, 1);
    go("hold without a self-test", 23, "h", 1e9, 1, -1, 0, 1, 1);
    path = 0; go("self-test, sending side broken", 23, "th", 1e9, 1, -1, 0, 1, 1); path = 1;
    q3_dead = 1; go("self-test, Q3 dead", 23, "th", 1e9, 1, -1, 0, 1, 1); q3_dead = 0;
    q2_dead = 1; go("self-test, line never rises", 23, "th", 1e9, 1, -1, 0, 1, 1); q2_dead = 0;
    sticky = 1; go("self-test, line never lets go", 23, "th", 1e9, 1, -1, 0, 1, 1); sticky = 0;
    car = 1; go("self-test, car on the line", 23, "th", 1e9, 1, -1, 0, 1, 1); car = 0;
    rise_us = 45; go("self-test, far too slow", 23, "th", 1e9, 1, -1, 0, 1, 1); rise_us = 4.3;
    go("self-test, joints bad", 23, "t", 1e9, 1, -1, 0, 0, 1);
    blue = 0; go("self-test, blue wire off", 23, "t", 1e9, 1, -1, 0, 1, 1); blue = 1;
    go("run twice", 37, "gkkkg", 1e9, 1, -1, 0, 1, 1);
    puts("PASS"); return 0;
}
