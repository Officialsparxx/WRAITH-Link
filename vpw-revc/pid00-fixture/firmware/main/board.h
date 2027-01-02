// SPDX-License-Identifier: GPL-3.0-or-later
// Shared isolated fixture pin states. GPIO9 is inhibited on startup.
#pragma once
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "bootloader_random.h"
#include "driver/gpio.h"
#include "driver/uart.h"
#include "esp_adc/adc_cali.h"
#include "esp_adc/adc_cali_scheme.h"
#include "esp_cpu.h"
#include "esp_private/regi2c_ctrl.h"
#include "esp_rom_sys.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "hal/adc_ll.h"
#include "soc/gpio_reg.h"

#if !CONFIG_IDF_TARGET_ESP32S3 || !CONFIG_APP_BUILD_TYPE_PURE_RAM_APP || !CONFIG_ESP_CONSOLE_UART_DEFAULT || !CONFIG_FREERTOS_UNICORE
#error "Requires the dedicated unicore ESP32-S3 RAM image."
#endif

enum { PUMP_A = 5, PUMP_B = 15, SEND = 9, LISTEN = 10 };

static void at_rest(void) {
    ESP_ERROR_CHECK(gpio_set_level(SEND, 1));
    ESP_ERROR_CHECK(gpio_set_level(PUMP_A, 0));
    ESP_ERROR_CHECK(gpio_set_level(PUMP_B, 0));
    const gpio_config_t out = {.pin_bit_mask = 1ULL << SEND, .mode = GPIO_MODE_INPUT_OUTPUT};
    const gpio_config_t off = {.pin_bit_mask = 1ULL << PUMP_A | 1ULL << PUMP_B, .mode = GPIO_MODE_OUTPUT};
    ESP_ERROR_CHECK(gpio_config(&out));
    ESP_ERROR_CHECK(gpio_config(&off));
}

static inline uint32_t cycles(void) { return esp_cpu_get_cycle_count(); }
static inline bool sender_high(void) { return (REG_READ(GPIO_IN_REG) & (1u << SEND)) != 0; }
#ifndef PASSIVE_INPUT_ONLY
#include "clocked.h"
static inline bool line_high(void) { return (REG_READ(GPIO_IN_REG) & (1u << LISTEN)) != 0; }
static inline void lock_timing(void) { portDISABLE_INTERRUPTS(); }
static inline void unlock_timing(void) { portENABLE_INTERRUPTS(); }
static uint32_t next_beat, half;
static bool side;
static void pump_init(uint32_t start, uint32_t ticks) {
    next_beat = start;
    half = 10 * ticks;
    side = false;
}

static inline void pump(uint32_t now) {
    if ((int32_t)(now - next_beat) >= 0) {
        REG_WRITE(GPIO_OUT_W1TC_REG, 1u << (side ? PUMP_A : PUMP_B));
        REG_WRITE(GPIO_OUT_W1TS_REG, 1u << (side ? PUMP_B : PUMP_A));
        side = !side;
        next_beat = now + half;
    }
}
#endif
