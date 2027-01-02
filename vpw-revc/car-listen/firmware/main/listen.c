// SPDX-License-Identifier: GPL-3.0-or-later
// WRAITH-Link Rev C listener, for the car. Loads into RAM only.
// It can only listen. pins_at_rest() runs first and nothing after it touches pins 5, 9 or 15 again, so the sender never gets a
// pump, a supply or a signal.
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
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

#if !CONFIG_IDF_TARGET_ESP32S3 || !CONFIG_APP_BUILD_TYPE_PURE_RAM_APP || !CONFIG_ESP_CONSOLE_UART_DEFAULT
#error "Build the RAM-only ESP32-S3 configuration with the UART0 console."
#endif

enum { PUMP_A = 5, PUMP_B = 15, SEND = 9, LISTEN = 10, MAX_BYTES = 32 };
// What a receiver has to accept, in microseconds (SAE J1850 VPW): short, long and start pulses, and the quiet that ends a message.
enum { SHORT_FROM = 34, SHORT_TO = 96, LONG_TO = 163, START_TO = 239 };

static void pins_at_rest(void) {
    ESP_ERROR_CHECK(gpio_set_level(SEND, 1)); // high keeps the sender off
    ESP_ERROR_CHECK(gpio_set_level(PUMP_A, 0));
    ESP_ERROR_CHECK(gpio_set_level(PUMP_B, 0));
    const gpio_config_t out = {.pin_bit_mask = 1ULL << SEND | 1ULL << PUMP_A | 1ULL << PUMP_B, .mode = GPIO_MODE_OUTPUT};
    ESP_ERROR_CHECK(gpio_config(&out));
}

// Hands text to the serial port without ever waiting, because waiting would mean missing pulses. Drops it if there is no room.
static unsigned dropped;
static void put(const char *text, int n) {
    if (uart_tx_chars(UART_NUM_0, text, (uint32_t)n) != n) ++dropped;
}

static uint8_t data[MAX_BYTES];
static unsigned bits;
static bool inside, spoiled;

static uint8_t crc(const uint8_t *d, unsigned n) {
    uint8_t c = 0xff;
    while (n--) {
        c ^= *d++;
        for (int i = 0; i < 8; ++i) c = (uint8_t)(c << 1 ^ (c & 0x80 ? 0x1d : 0));
    }
    return (uint8_t)~c;
}

static void finish(uint32_t ms) {
    inside = false;
    const unsigned n = bits / 8;
    if (!n) return;
    const bool too_long = n > MAX_BYTES;
    const char *how = too_long ? "long" : spoiled || bits % 8 ? "broken" : n > 1 && crc(data, n - 1) == data[n - 1] ? "good" : "crc";
    char line[110];
    int at = snprintf(line, sizeof line, "LISTEN MSG %u ", (unsigned)ms);
    for (unsigned i = 0; i < n && i < MAX_BYTES; ++i) at += snprintf(line + at, sizeof line - (size_t)at, "%02X", data[i]);
    at += snprintf(line + at, sizeof line - (size_t)at, " %s\n", how);
    put(line, at);
}

static void bit(bool one) {
    if (bits < MAX_BYTES * 8) {
        uint8_t *d = &data[bits / 8];
        *d = (uint8_t)(*d << 1 | one);
    }
    ++bits;
}

// One pulse has just ended: how long the line was up (or down).
static void pulse(bool was_up, uint32_t us, uint32_t ms) {
    if (was_up && us > LONG_TO && us <= START_TO) { // a start pulse always begins a new message
        if (inside) { spoiled = true; finish(ms); }
        inside = true;
        spoiled = false;
        bits = 0;
    } else if (inside) {
        if (!was_up && us > LONG_TO) finish(ms); // the message ended and somebody answered inside the same frame
        else if (us <= SHORT_FROM || us > LONG_TO) spoiled = true;
        else bit((us <= SHORT_TO) == was_up); // short up or long down is a 1
    }
}

// Startup ties the chip's own 1.1 V reference to the ADC input, to make random numbers. Booting from flash unties it again, but a
// program loaded into RAM never does that. Left tied, every pin the ADC looks at is pulled toward 1.1 V. Call this before using
// the ADC. The setting can only be written while its internal bus is on.
static void untie_adc_reference(void) {
    regi2c_saradc_enable();
    bootloader_random_disable();
    regi2c_saradc_disable();
}

static int rest_mv(void) {
    untie_adc_reference();
    adc_oneshot_unit_handle_t adc;
    adc_cali_handle_t cal;
    const adc_oneshot_unit_init_cfg_t unit = {.unit_id = ADC_UNIT_1};
    const adc_oneshot_chan_cfg_t wide = {.atten = ADC_ATTEN_DB_12, .bitwidth = ADC_BITWIDTH_12};
    const adc_cali_curve_fitting_config_t config = {.unit_id = ADC_UNIT_1, .chan = ADC_CHANNEL_9, .atten = ADC_ATTEN_DB_12, .bitwidth = ADC_BITWIDTH_12};
    ESP_ERROR_CHECK(adc_oneshot_new_unit(&unit, &adc));
    ESP_ERROR_CHECK(adc_oneshot_config_channel(adc, ADC_CHANNEL_9, &wide));
    ESP_ERROR_CHECK(adc_cali_create_scheme_curve_fitting(&config, &cal));
    vTaskDelay(pdMS_TO_TICKS(20));
    int sum = 0;
    for (int i = 0; i < 64; ++i) {
        int raw, mv;
        // ESP-IDF 5.5.3 can keep the last S3 pad selected (espressif/esp-idf#19442).
        // This single-task RAM application exclusively owns ADC1.
        esp_err_t status = adc_oneshot_read(adc, ADC_CHANNEL_9, &raw);
        adc_oneshot_ll_disable_channel(ADC_UNIT_1);
        ESP_ERROR_CHECK(status);
        ESP_ERROR_CHECK(adc_cali_raw_to_voltage(cal, raw, &mv));
        sum += mv;
    }
    ESP_ERROR_CHECK(adc_cali_delete_scheme_curve_fitting(cal));
    ESP_ERROR_CHECK(adc_oneshot_del_unit(adc));
    return sum / 64;
}

void app_main(void) {
    pins_at_rest(); // before anything else
    const int rest = rest_mv();
    const gpio_config_t in = {.pin_bit_mask = 1ULL << LISTEN, .mode = GPIO_MODE_INPUT};
    ESP_ERROR_CHECK(gpio_config(&in));
    ESP_ERROR_CHECK(uart_driver_install(UART_NUM_0, 256, 0, 0, NULL, 0));
    printf("LISTEN READY 1 %d\n", rest);
    fflush(stdout);

    const uint32_t tick = esp_rom_get_cpu_ticks_per_us(), cap = 1000000 * tick;
    uint32_t changed = esp_cpu_get_cycle_count(), ms_mark = changed, ms = 0, up_ms = 0, edges = 0;
    bool up = false;
    for (;;) {
        const uint32_t now = esp_cpu_get_cycle_count();
        const bool v = REG_READ(GPIO_IN_REG) >> LISTEN & 1;
        const uint32_t held = now - changed;
        if (v != up) {
            pulse(up, held / tick, ms);
            up = v;
            changed = now;
            ++edges;
        } else if (!up && inside && held > (uint32_t)START_TO * tick) {
            finish(ms); // quiet again: the message is over
        } else if (held > cap) {
            changed = now - cap; // the clock wraps every half minute, so never let this grow
        }
        if (now - ms_mark >= 1000 * tick) {
            ms_mark += 1000 * tick;
            up_ms += up;
            if (++ms % 1000 == 0) {
                char line[60];
                put(line, snprintf(line, sizeof line, "LISTEN TICK %u %u %u %u\n", (unsigned)(ms / 1000), (unsigned)edges, (unsigned)up_ms, dropped));
                edges = up_ms = 0;
            }
        }
    }
}
