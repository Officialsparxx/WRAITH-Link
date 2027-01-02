// SPDX-License-Identifier: GPL-3.0-or-later
// ESP32-S3 ADC1 channel 9 = GPIO10. Single owner. No digital pulls.
// This target uses a 4-bit channel field. Truncating it to three bits
// would silently measure channel 1 instead of channel 9.
#pragma once
#include "esp_adc/adc_continuous.h"
#include "esp_adc/adc_cali.h"
#include "esp_adc/adc_cali_scheme.h"
#include "esp_private/regi2c_ctrl.h"
#include "bootloader_random.h"
#include "soc/soc_caps.h"

enum { RATE = 78125, BLOCK = 64, ADC_TOP = 4095, CAL_LIMIT = 2900, START_LIMIT = 150 };
_Static_assert(sizeof(adc_digi_output_data_t) == 4 && SOC_ADC_DIGI_RESULT_BYTES == 4,
               "Requires ESP32-S3 ADC TYPE2 four-byte samples");
_Static_assert(RATE <= SOC_ADC_SAMPLE_FREQ_THRES_HIGH, "ADC rate exceeds the IDF maximum");
static adc_continuous_handle_t adc;
static adc_cali_handle_t cal;
static volatile bool overrun;

static bool overflow(adc_continuous_handle_t h, const adc_continuous_evt_data_t *e, void *arg) {
    (void)h; (void)e; (void)arg;
    overrun = true;
    return false;
}

static int millivolts(unsigned raw) {
    int mv = 0;
    ESP_ERROR_CHECK(adc_cali_raw_to_voltage(cal, (int)raw, &mv));
    return mv;
}

static bool make_adc(adc_continuous_callback_t callback) {
    // RAM-only boot leaves the entropy source tied to the ADC pad.
    regi2c_saradc_enable();
    bootloader_random_disable();
    regi2c_saradc_disable();
    int pin = -1;
    ESP_ERROR_CHECK(adc_continuous_channel_to_io(ADC_UNIT_1, ADC_CHANNEL_9, &pin));
    if (pin != LISTEN) return false;
    const adc_cali_curve_fitting_config_t cc = {
        .unit_id = ADC_UNIT_1, .chan = ADC_CHANNEL_9, .atten = ADC_ATTEN_DB_12,
        .bitwidth = ADC_BITWIDTH_12,
    };
    ESP_ERROR_CHECK(adc_cali_create_scheme_curve_fitting(&cc, &cal));
    const adc_continuous_handle_cfg_t hc = {
        .max_store_buf_size = 32768,
        .conv_frame_size = BLOCK * sizeof(adc_digi_output_data_t),
    };
    ESP_ERROR_CHECK(adc_continuous_new_handle(&hc, &adc));
    adc_digi_pattern_config_t pattern = {
        .unit = ADC_UNIT_1, .channel = ADC_CHANNEL_9, .atten = ADC_ATTEN_DB_12,
        .bit_width = ADC_BITWIDTH_12,
    };
    const adc_continuous_config_t config = {
        .pattern_num = 1, .adc_pattern = &pattern, .sample_freq_hz = RATE,
        .conv_mode = ADC_CONV_SINGLE_UNIT_1, .format = ADC_DIGI_OUTPUT_FORMAT_TYPE2,
    };
    ESP_ERROR_CHECK(adc_continuous_config(adc, &config));
    const adc_continuous_evt_cbs_t hooks = {.on_conv_done = callback, .on_pool_ovf = overflow};
    ESP_ERROR_CHECK(adc_continuous_register_event_callbacks(adc, &hooks, NULL));
    return true;
}
