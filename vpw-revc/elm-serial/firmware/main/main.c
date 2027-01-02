// SPDX-License-Identifier: GPL-3.0-or-later
// WRAITH-Link RX. The application can only talk to UART0 and observe GPIO10.
// No active bus code, synthetic replies, wireless services or flash writes.
#include "bootloader_random.h"
#include "driver/gpio.h"
#include "driver/uart.h"
#include "esp_cpu.h"
#include "esp_private/regi2c_ctrl.h"
#include "esp_rom_sys.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "hal/uart_ll.h"
#include "soc/gpio_reg.h"
#include "monitor.h"

#if defined(WL_TEST_PEER) || !CONFIG_IDF_TARGET_ESP32S3 || !CONFIG_APP_BUILD_TYPE_PURE_RAM_APP || \
    !CONFIG_FREERTOS_UNICORE || !CONFIG_ESP_CONSOLE_UART_DEFAULT
#error "Only the receiver-only RAM configuration may build for Rev C."
#endif

enum { A=5, B=15, SEND=9, LISTEN=10, BAUD=38400 };
static inline bool high(void) { return (REG_READ(GPIO_IN_REG) & (1u << LISTEN)) != 0; }

static void input_only(void) {
    ESP_ERROR_CHECK(gpio_set_level(SEND, 1));
    ESP_ERROR_CHECK(gpio_set_level(A, 0));
    ESP_ERROR_CHECK(gpio_set_level(B, 0));
    const gpio_config_t out = {.pin_bit_mask=(1ULL<<SEND)|(1ULL<<A)|(1ULL<<B), .mode=GPIO_MODE_OUTPUT};
    ESP_ERROR_CHECK(gpio_config(&out));
    regi2c_saradc_enable();
    bootloader_random_disable();
    regi2c_saradc_disable();
    const gpio_config_t in = {.pin_bit_mask=1ULL<<LISTEN, .mode=GPIO_MODE_INPUT};
    ESP_ERROR_CHECK(gpio_config(&in));
}

static void write_reply(const char *line) {
    if (line) {
        size_t len = strlen(line);
        if (uart_write_bytes(UART_NUM_0, line, len) != (int)len) abort();
    }
}

static void monitor(WlElm *s, unsigned ticks) {
    WlMonitor rx;
    uint32_t poll = esp_cpu_get_cycle_count();
    wl_begin(&rx, ticks, poll, high());
    while (s->monitor) {
        uint32_t now = esp_cpu_get_cycle_count();
        const char *line = wl_watch(&rx, s, now, high());
        if (line) {
            size_t n = strlen(line);
            if (uart_ll_get_txfifo_len(UART_LL_GET_HW(UART_NUM_0)) < n ||
                uart_tx_chars(UART_NUM_0, line, n) != (int)n) {
                write_reply(wl_stop(s, "BUFFER FULL"));
                break;
            }
        }
        if (now - poll >= 500u*ticks) {
            poll = now;
            uint8_t b;
            int n = uart_read_bytes(UART_NUM_0, &b, 1, 0);
            if (n < 0) { write_reply(wl_stop(s, "STOPPED")); break; }
            if (n == 1) write_reply(wl_feed(s, b));
        }
    }
}

void app_main(void) {
    input_only();
    unsigned ticks = esp_rom_get_cpu_ticks_per_us();
    if (!ticks || ticks > 240) return;
    ESP_ERROR_CHECK(uart_driver_install(UART_NUM_0, 1024, 0, 0, NULL, 0));
    ESP_ERROR_CHECK(uart_wait_tx_done(UART_NUM_0, pdMS_TO_TICKS(100)));
    ESP_ERROR_CHECK(uart_set_baudrate(UART_NUM_0, BAUD));
    ESP_ERROR_CHECK(uart_flush_input(UART_NUM_0));
    WlElm link;
    wl_init(&link);
    for (;;) {
        uint8_t b;
        int n = uart_read_bytes(UART_NUM_0, &b, 1, pdMS_TO_TICKS(1000));
        if (n < 0) return;
        if (!n) {
            if (link.used || link.invalid || link.stop_tail) {
                link.used = 0;
                link.invalid = true;  // discard through CR even after a timeout
                link.stop_tail = false;
            }
            continue;
        }
        write_reply(wl_feed(&link, b));
        if (link.monitor) monitor(&link, ticks);
    }
}
