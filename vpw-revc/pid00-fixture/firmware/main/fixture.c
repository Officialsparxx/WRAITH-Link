// SPDX-License-Identifier: GPL-3.0-or-later
// Rev C isolated test fixture. ESP32-S3 RAM only. No vehicle qualification.
// ADC startup and release based on the 0.1.2 listener. No pull tests or
// sending-path probes. The pump and SEND stay inhibited until a fresh arm.
#include "board.h"
#include "esp_adc/adc_oneshot.h"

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

#include "run.h"

static bool arm(uint32_t tag, int mv) {
    char expected[48];
    int n = snprintf(expected, sizeof expected, "DETACHED PID00 %08X\r", (unsigned)tag);
    if (n <= 0 || n >= (int)sizeof expected || uart_flush_input(UART_NUM_0) != ESP_OK) return false;
    printf("FIXTURE READY 1 %08X %d\n", (unsigned)tag, mv);
    fflush(stdout);
    for (int i = 0; i < n; ++i) {
        uint8_t c;
        if (uart_read_bytes(UART_NUM_0, &c, 1, pdMS_TO_TICKS(i ? 200 : 4000)) != 1 ||
            c != (uint8_t)expected[i]) return false;
    }
    size_t extra = 0;
    return uart_get_buffered_data_len(UART_NUM_0, &extra) == ESP_OK && !extra;
}

void app_main(void) {
    at_rest();
    int mv = rest_mv();
    const gpio_config_t in = {.pin_bit_mask = 1ULL << LISTEN, .mode = GPIO_MODE_INPUT};
    ESP_ERROR_CHECK(gpio_config(&in));
    ESP_ERROR_CHECK(uart_driver_install(UART_NUM_0, 256, 0, 0, NULL, 0));
    uint32_t ticks = esp_rom_get_cpu_ticks_per_us();
    if (mv < 0 || mv > 150 || !ticks || ticks > 240 || !sender_high() ||
        !setup_clocked(ticks) || !sender_high() || line_high()) {
        puts("FIXTURE STOP preflight");
        fflush(stdout);
        return;
    }
    // Correlates a command to this prompt. No authentication claim.
    uint32_t tag = cycles();
    if (!arm(tag, mv)) {
        puts("FIXTURE STOP unarmed");
        fflush(stdout);
        return;
    }
    int code = run_once(ticks);
    inhibit();
    printf("FIXTURE RESULT 1 %08X %d %d %d %d %d %d %d %d %d ", (unsigned)tag,
           code, fired, tx.seen, tx.changed, rx.edges, rx.started, rx.discarded,
           rx.crc_errors, max_gap_us);
    if (code == REPLY_OK) {
        for (unsigned i = 0; i < sizeof rx.data; ++i) printf("%02X", rx.data[i]);
    } else putchar('-');
    putchar('\n');
    fflush(stdout);
    // No loop, hold mode, polling function, command interpreter or re-arm.
}
