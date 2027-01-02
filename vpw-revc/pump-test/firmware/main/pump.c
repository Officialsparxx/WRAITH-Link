// SPDX-License-Identifier: GPL-3.0-or-later
// WRAITH-Link Rev C pump test. Loads into RAM only. Runs the pump, so Q1 can be seen working and the blue board's screw can be set,
// checks Q3, and lets the adapter send to itself on the desk. Only the self-test and the hold that follows it ever send. Otherwise
// pin 9 stays high while the pump runs, which keeps the transmitter off.
#include <stdbool.h>
#include <stdio.h>
#include "bootloader_random.h"
#include "driver/gpio.h"
#include "driver/uart.h"
#include "esp_adc/adc_cali.h"
#include "esp_adc/adc_cali_scheme.h"
#include "esp_adc/adc_oneshot.h"
#include "esp_cpu.h"
#include "esp_private/regi2c_ctrl.h"
#include "esp_rom_sys.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "hal/adc_ll.h"
#include "soc/gpio_reg.h"
#include "limits_mv.h"

#if !CONFIG_IDF_TARGET_ESP32S3 || !CONFIG_APP_BUILD_TYPE_PURE_RAM_APP || !CONFIG_ESP_CONSOLE_UART_DEFAULT
#error "Build the RAM-only ESP32-S3 configuration with the UART0 console."
#endif

enum { PUMP_A = 5, PUMP_B = 15, SEND = 9, LISTEN = 10, SPARE = 4 }; // nothing is wired to pin 4
enum { HALF_US = 10, PER_MS = 1000 / HALF_US, QUIET_MS = 1500, LIMIT_MS = 10 * 60 * 1000, LINE_US = 200 };

static adc_oneshot_unit_handle_t adc;
static adc_cali_handle_t cal_send, cal_listen, cal_spare;
static bool watch_line = true; // pin 10 is only worth watching if it rests low
static bool blue_off;          // nothing is plugged onto pin 10

static void say(const char *what, const char *result, int mv) {
    printf("PUMP CHECK %s %s %d\n", what, result, mv);
    fflush(stdout);
}

static void set_up(gpio_num_t pin, gpio_mode_t mode) {
    const gpio_config_t config = {.pin_bit_mask = 1ULL << pin, .mode = mode};
    ESP_ERROR_CHECK(gpio_config(&config));
}

// The resting state. The level is set before the output turns on, so the pin never dips.
static void hold_send_high(void) {
    ESP_ERROR_CHECK(gpio_set_level(SEND, 1));
    set_up(SEND, GPIO_MODE_OUTPUT);
}

// Startup ties the chip's own 1.1 V reference to the ADC input, to make random numbers. Booting from flash unties it again, but a
// program loaded into RAM never does that. Left tied, every pin the ADC looks at is pulled toward 1.1 V. Call this before using
// the ADC. The setting can only be written while its internal bus is on.
static void untie_adc_reference(void) {
    regi2c_saradc_enable();
    bootloader_random_disable();
    regi2c_saradc_disable();
}

static void to_adc(adc_channel_t channel) { // also disconnects the pin's output and pulls
    const adc_oneshot_chan_cfg_t wide = {.atten = ADC_ATTEN_DB_12, .bitwidth = ADC_BITWIDTH_12};
    ESP_ERROR_CHECK(adc_oneshot_config_channel(adc, channel, &wide));
}

static int read_mv(adc_channel_t channel, adc_cali_handle_t cal) {
    vTaskDelay(pdMS_TO_TICKS(20));
    int sum = 0;
    for (int i = 0; i < 64; ++i) {
        int raw, mv;
        // ESP-IDF 5.5.3 can keep the last S3 pad selected (espressif/esp-idf#19442).
        // This single-task RAM application exclusively owns ADC1.
        esp_err_t status = adc_oneshot_read(adc, channel, &raw);
        adc_oneshot_ll_disable_channel(ADC_UNIT_1);
        ESP_ERROR_CHECK(status);
        ESP_ERROR_CHECK(adc_cali_raw_to_voltage(cal, raw, &mv));
        sum += mv;
    }
    return sum / 64;
}

// How a pin answers to being pulled. Voltages with the chip's pull-down, with nothing, and with its pull-up, then the plain
// high or low it reads with the pull-up and with the pull-down.
typedef struct { int down, none, up, high_up, high_down; } Feel;

static Feel feel(gpio_num_t pin, adc_channel_t channel, adc_cali_handle_t cal) {
    Feel f;
    set_up(pin, GPIO_MODE_INPUT);
    ESP_ERROR_CHECK(gpio_pullup_en(pin));
    vTaskDelay(pdMS_TO_TICKS(10));
    f.high_up = gpio_get_level(pin);
    ESP_ERROR_CHECK(gpio_pullup_dis(pin));
    ESP_ERROR_CHECK(gpio_pulldown_en(pin));
    vTaskDelay(pdMS_TO_TICKS(10));
    f.high_down = gpio_get_level(pin);
    to_adc(channel);
    ESP_ERROR_CHECK(gpio_pulldown_en(pin));
    f.down = read_mv(channel, cal);
    ESP_ERROR_CHECK(gpio_pulldown_dis(pin));
    f.none = read_mv(channel, cal);
    ESP_ERROR_CHECK(gpio_pullup_en(pin));
    f.up = read_mv(channel, cal);
    ESP_ERROR_CHECK(gpio_pullup_dis(pin));
    return f;
}

// Measured with the pump off. R13 may come later: it only matters if the ESP restarts while the pump is charged, when it
// keeps pin 9 under 3.6 V. Here pin 9 is driven the whole time, so the run itself does not need it.
static bool joints_ok(bool without_r13) {
    hold_send_high();
    const Feel spare = feel(SPARE, ADC_CHANNEL_3, cal_spare), ten = feel(LISTEN, ADC_CHANNEL_9, cal_listen);
    // Let go of pin 9 for a moment. R13 has to hold it up by itself, and pin 10 should not notice.
    to_adc(ADC_CHANNEL_8);
    ESP_ERROR_CHECK(gpio_pulldown_en(SEND));
    ESP_ERROR_CHECK(gpio_pulldown_en(LISTEN));
    const int r13 = read_mv(ADC_CHANNEL_8, cal_send);
    const int follow = ten.down - read_mv(ADC_CHANNEL_9, cal_listen);
    hold_send_high();
    set_up(SPARE, GPIO_MODE_INPUT);
    set_up(LISTEN, GPIO_MODE_INPUT);
    printf("PUMP DETAIL %d %d %d %d%d %d %d %d %d%d\n", ten.down, ten.none, ten.up, ten.high_up, ten.high_down,
           spare.down, spare.none, spare.up, spare.high_up, spare.high_down);

    // A pin that goes wherever it is pulled has nothing plugged onto it. Q1, Q3 and the blue board do not need pin 10.
    blue_off = ten.high_up && !ten.high_down;
    const bool apart_ok = follow <= FOLLOW_MAX, r13_ok = r13 >= R13_MIN;
    const bool line_ok = !apart_ok || ten.none <= REST_USABLE; // touching joints explain a high pin 10 by themselves
    const bool ground_ok = ten.up >= GROUND_MIN && ten.up <= GROUND_MAX;
    watch_line = true;
    if (blue_off) {
        ESP_ERROR_CHECK(gpio_pulldown_en(LISTEN));
        vTaskDelay(pdMS_TO_TICKS(10));
        watch_line = !gpio_get_level(LISTEN);
    }
    say("apart", blue_off ? "skip" : apart_ok ? "ok" : "bad", follow < 0 ? 0 : follow);
    say("line", blue_off ? "skip" : !line_ok ? "bad" : apart_ok && ten.none > REST_MAX ? "high" : "ok", ten.none);
    say("r13", r13_ok ? "ok" : "bad", r13);
    say("ground", blue_off ? "skip" : ground_ok ? "ok" : ten.up < GROUND_MIN ? "short" : "open", ten.up);
    return (blue_off || (apart_ok && line_ok && ground_ok)) && (r13_ok || without_r13);
}

// Every pulse is made here, one at a time. If this loop ever stops, so does the pump, and the circuit switches itself off.
static const char *run_pump(void) {
    const uint32_t a = 1u << PUMP_A, b = 1u << PUMP_B, listen = 1u << LISTEN;
    const uint32_t half = HALF_US * esp_rom_get_cpu_ticks_per_us();
    uint32_t next = esp_cpu_get_cycle_count(), high_us = 0, quiet = 0, ms = 0;
    const char *why = NULL;
    for (uint32_t n = 0; !why; ++n) {
        REG_WRITE(GPIO_OUT_W1TC_REG, n & 1 ? a : b);
        REG_WRITE(GPIO_OUT_W1TS_REG, n & 1 ? b : a);
        high_us = REG_READ(GPIO_IN_REG) & listen ? high_us + HALF_US : 0;
        if (high_us >= LINE_US && watch_line) why = "line"; // something is driving the data line
        if (n % PER_MS == 0) {
            uint8_t key;
            ++quiet;
            for (int i = 0; i < 8 && uart_read_bytes(UART_NUM_0, &key, 1, 0) == 1; ++i) { // a few at most, so the pulses never wait
                if (key == 'k') quiet = 0;
                else why = "asked";
            }
            if (quiet > QUIET_MS) why = "quiet"; // the window on the computer went away
            if (++ms >= LIMIT_MS) why = "time";
            if (ms % 1000 == 0) printf("PUMP RUN %u\n", (unsigned)(ms / 1000));
        }
        next += half;
        int32_t left = (int32_t)(next - esp_cpu_get_cycle_count());
        if (left < -(int32_t)half) next -= (uint32_t)left; // fell behind: carry on from now instead of rushing
        while ((int32_t)(next - esp_cpu_get_cycle_count()) > 0) { }
    }
    REG_WRITE(GPIO_OUT_W1TC_REG, a | b);
    return why;
}

// Q3 check. Lets pin 9 go low, so joint K should rise, until the computer says so, goes quiet, or two minutes pass.
static void let_go_of_q3(void) {
    to_adc(ADC_CHANNEL_9);
    ESP_ERROR_CHECK(gpio_set_level(SEND, 0));
    printf("PUMP Q3 low %d\n", read_mv(ADC_CHANNEL_9, cal_listen)); // the data line should not notice
    fflush(stdout);
    for (int quiet = 0, ms = 0; quiet < QUIET_MS && ms < 120000; quiet += 50, ms += 50) {
        uint8_t key;
        if (uart_read_bytes(UART_NUM_0, &key, 1, pdMS_TO_TICKS(50)) != 1) continue;
        if (key != 'k') break;
        quiet = 0;
    }
    ESP_ERROR_CHECK(gpio_set_level(SEND, 1));
    set_up(LISTEN, GPIO_MODE_INPUT);
    puts("PUMP Q3 high");
}

// ---- Self-test, desk only. The adapter sends on its own line and listens to it.
enum { MAX_RUNS = 1 + 8 * 8, ROUNDS = 100 };
static uint32_t tick, beat_next;
static bool beat_side, passed;

// One look at the clock, and one pump pulse whenever it is due.
static inline uint32_t beat(void) {
    const uint32_t now = esp_cpu_get_cycle_count();
    if ((int32_t)(now - beat_next) >= 0) {
        REG_WRITE(GPIO_OUT_W1TC_REG, 1u << (beat_side ? PUMP_A : PUMP_B));
        REG_WRITE(GPIO_OUT_W1TS_REG, 1u << (beat_side ? PUMP_B : PUMP_A));
        beat_side = !beat_side;
        beat_next = now + HALF_US * tick;
    }
    return now;
}

static inline bool heard(void) { return REG_READ(GPIO_IN_REG) >> LISTEN & 1; }
static inline void drive(bool up) { REG_WRITE(up ? GPIO_OUT_W1TC_REG : GPIO_OUT_W1TS_REG, 1u << SEND); } // pin 9 low lifts the line

// Keep pumping until the line is at this level. Tenths of a microsecond, or -1 if it takes longer than limit_us.
static int until(bool level, uint32_t limit_us) {
    const uint32_t from = beat();
    for (;;) {
        const uint32_t now = beat();
        if (heard() == level) return (int)((now - from) * 10 / tick);
        if (now - from > limit_us * tick) return -1;
    }
}

// Keep pumping with the transmitter off. False as soon as the line is up for more than 20 us by itself.
static bool stays_quiet(uint32_t us) {
    const uint32_t from = beat();
    uint32_t low = from;
    for (uint32_t now = from; now - from < us * tick; now = beat()) {
        if (!heard()) low = now;
        else if (now - low > 20 * tick) return false;
    }
    return true;
}

// Send one message with real VPW timing and read it back from pin 10 at the same time.
static bool message(const uint8_t *data, unsigned len) {
    uint16_t runs[MAX_RUNS], seen[MAX_RUNS + 2];
    unsigned n = 1, got = 0, next = 0;
    runs[0] = 200;
    for (unsigned i = 0; i < len * 8; ++i, ++n) runs[n] = (n % 2 == 0) == (data[i / 8] >> (7 - i % 8) & 1) ? 64 : 128;
    bool up = false, started = false;
    portDISABLE_INTERRUPTS(); // about 7 ms
    uint32_t due = beat(), changed = due, end = due;
    for (;;) {
        const uint32_t now = beat();
        if (next <= n && (int32_t)(now - due) >= 0) {
            drive(next < n && next % 2 == 0);
            if (next < n) due += runs[next] * tick;
            else end = now;
            ++next;
        }
        if (heard() != up) {
            if (started && got < MAX_RUNS + 2) seen[got++] = (uint16_t)((now - changed) / tick);
            started = true;
            up = !up;
            changed = now;
        }
        if (next > n && now - end > 400 * tick) break;
    }
    portENABLE_INTERRUPTS();
    if (up || got != n || seen[0] <= 163 || seen[0] > 239) return false;
    for (unsigned i = 1; i < n; ++i) { // the same windows a real module uses
        const bool bit = (seen[i] <= 96) == (i % 2 == 0);
        if (seen[i] <= 34 || seen[i] > 163 || bit != (data[(i - 1) / 8] >> (7 - (i - 1) % 8) & 1)) return false;
    }
    return true;
}

static void stop_pumping(void) {
    drive(false);
    REG_WRITE(GPIO_OUT_W1TC_REG, 1u << PUMP_A | 1u << PUMP_B);
}

static const char *self_test(void) {
    static const uint8_t one[] = {0x00, 0xff, 0x55, 0x11, 0xb8}, two[] = {0x48, 0x6b, 0x10, 0x41, 0x0c, 0x1a, 0xf8, 0xb2};
    passed = false;
    // Right after a run the board still holds some charge, so give the readings a few seconds to settle before giving up.
    for (int tries = 1; !joints_ok(false); ++tries) {
        if (tries == 4) return "joints";
        vTaskDelay(pdMS_TO_TICKS(1500));
    }
    if (blue_off) return "blue";
    // First a harmless trickle. With the pump off the blue board still passes about 1 V, and pin 9 low lets some of it through.
    to_adc(ADC_CHANNEL_9);
    const int rest = read_mv(ADC_CHANNEL_9, cal_listen);
    ESP_ERROR_CHECK(gpio_set_level(SEND, 0));
    const int fed = read_mv(ADC_CHANNEL_9, cal_listen);
    ESP_ERROR_CHECK(gpio_set_level(SEND, 1));
    set_up(LISTEN, GPIO_MODE_INPUT);
    printf("PUMP SELF path %d\n", fed - rest);
    if (fed - rest < PATH_MIN) return "path";
    for (int i = 0; i < 25000; ++i) { // half a second of listening: a car would be talking
        if (heard()) return "busy";
        esp_rom_delay_us(20);
    }
    tick = esp_rom_get_cpu_ticks_per_us();
    beat_next = esp_cpu_get_cycle_count();
    beat_side = false;
    const char *why = stays_quiet(60000) ? NULL : "stuck";
    int rise = 0, fall = 0, good = 0;
    for (int i = 0; !why && i < 20; ++i) {
        drive(true);
        const int r = until(true, 150);
        if (r >= 0) esp_rom_delay_us(5);
        drive(false);
        const int f = until(false, 1000);
        if (r > rise) rise = r;
        if (f > fall) fall = f;
        why = r < 0 ? "never" : f < 0 ? "holds" : stays_quiet(2000) ? NULL : "stuck";
    }
    for (int i = 0; !why && i < ROUNDS; ++i) {
        good += i % 2 ? message(two, sizeof(two)) : message(one, sizeof(one));
        if (!stays_quiet(3000)) why = "holds";
    }
    stop_pumping();
    printf("PUMP SELF pulse %d %d\nPUMP SELF heard %d %d\n", rise, fall, good, ROUNDS);
    if (!why && good < ROUNDS) why = "garbled";
    passed = !why;
    return why ? why : "ok";
}

// After a good self-test only: hold the line up so a meter can read it. Same keep-alive rule as the pump, 30 seconds at most.
static const char *hold_up(void) {
    beat_next = esp_cpu_get_cycle_count();
    const char *why = stays_quiet(40000) ? NULL : "stuck";
    if (!why) {
        drive(true);
        if (until(true, 150) < 0) why = "never";
    }
    if (!why) {
        puts("PUMP HOLD up");
        fflush(stdout);
    }
    uint32_t ms = 0, quiet = 0, from = beat(), high = from;
    while (!why) {
        const uint32_t now = beat();
        if (heard()) high = now;
        else if (now - high > LINE_US * tick) why = "sagged";
        if (now - from < 1000 * tick) continue;
        from = now;
        uint8_t key;
        for (int i = 0; i < 8 && uart_read_bytes(UART_NUM_0, &key, 1, 0) == 1; ++i) {
            if (key == 'k') quiet = 0;
            else why = "asked";
        }
        if (++quiet > QUIET_MS) why = "quiet";
        if (++ms >= 30000) why = "time";
    }
    drive(false);
    if (until(false, 1000) < 0) why = "holds";
    stop_pumping();
    return why;
}

static adc_cali_handle_t calibrate(adc_channel_t channel) {
    const adc_cali_curve_fitting_config_t config = {
        .unit_id = ADC_UNIT_1, .chan = channel, .atten = ADC_ATTEN_DB_12, .bitwidth = ADC_BITWIDTH_12,
    };
    adc_cali_handle_t cal;
    ESP_ERROR_CHECK(adc_cali_create_scheme_curve_fitting(&config, &cal));
    return cal;
}

void app_main(void) {
    hold_send_high(); // before anything else
    for (int i = 0; i < 2; ++i) {
        const gpio_num_t pin = i ? PUMP_B : PUMP_A;
        ESP_ERROR_CHECK(gpio_set_level(pin, 0));
        set_up(pin, GPIO_MODE_OUTPUT);
    }
    untie_adc_reference();
    const adc_oneshot_unit_init_cfg_t unit = {.unit_id = ADC_UNIT_1};
    ESP_ERROR_CHECK(adc_oneshot_new_unit(&unit, &adc));
    cal_send = calibrate(ADC_CHANNEL_8);
    cal_listen = calibrate(ADC_CHANNEL_9);
    cal_spare = calibrate(ADC_CHANNEL_3);
    ESP_ERROR_CHECK(uart_driver_install(UART_NUM_0, 256, 0, 0, NULL, 0));
    ESP_ERROR_CHECK(uart_flush_input(UART_NUM_0));
    puts("PUMP READY 1");
    fflush(stdout);
    for (;;) {
        uint8_t key;
        if (uart_read_bytes(UART_NUM_0, &key, 1, portMAX_DELAY) != 1) continue;
        if (key == 'c') {
            puts(joints_ok(false) ? "PUMP JOINTS good" : "PUMP JOINTS bad");
        } else if (key == '0') {
            let_go_of_q3();
        } else if (key == 't') {
            const char *how = self_test();
            printf("PUMP SELF done %s\n", how);
            fflush(stdout);
            vTaskDelay(pdMS_TO_TICKS(300));
            ESP_ERROR_CHECK(uart_flush_input(UART_NUM_0));
        } else if (key == 'h') {
            const char *why = passed ? hold_up() : "refused";
            printf("PUMP HOLD down %s\n", why);
            fflush(stdout);
            vTaskDelay(pdMS_TO_TICKS(300));
            ESP_ERROR_CHECK(uart_flush_input(UART_NUM_0));
        } else if (key == 'g' || key == 'n') { // n: go ahead with no R13 yet
            if (!joints_ok(key == 'n')) {
                puts("PUMP OFF refused");
            } else {
                puts("PUMP ON");
                fflush(stdout);
                const char *why = run_pump();
                printf("PUMP OFF %s\n", why);
                fflush(stdout);
                vTaskDelay(pdMS_TO_TICKS(300)); // pin 9 stays high while the pump's charge drains away
                ESP_ERROR_CHECK(uart_flush_input(UART_NUM_0));
            }
        } // anything else is ignored here, including leftover keep-alives
        fflush(stdout);
    }
}
