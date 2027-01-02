// SPDX-License-Identifier: GPL-3.0-or-later
// The same detached ADC1 release sequence as the isolated fixture.
#pragma once
#include "esp_adc/adc_oneshot.h"

static int idle_mv(bool startup) {
    if (startup) {
        regi2c_saradc_enable();
        bootloader_random_disable();
        regi2c_saradc_disable();
    }
    adc_oneshot_unit_handle_t adc;
    adc_cali_handle_t cal;
    const adc_oneshot_unit_init_cfg_t unit = {.unit_id = ADC_UNIT_1};
    const adc_oneshot_chan_cfg_t range = {.atten = ADC_ATTEN_DB_12, .bitwidth = ADC_BITWIDTH_12};
    const adc_cali_curve_fitting_config_t config = {
        .unit_id=ADC_UNIT_1, .chan=ADC_CHANNEL_9, .atten=ADC_ATTEN_DB_12, .bitwidth=ADC_BITWIDTH_12
    };
    ESP_ERROR_CHECK(adc_oneshot_new_unit(&unit, &adc));
    ESP_ERROR_CHECK(adc_oneshot_config_channel(adc, ADC_CHANNEL_9, &range));
    ESP_ERROR_CHECK(adc_cali_create_scheme_curve_fitting(&config, &cal));
    vTaskDelay(pdMS_TO_TICKS(20));
    int sum = 0;
    for (int i=0; i<64; ++i) {
        int raw, mv;
        esp_err_t status = adc_oneshot_read(adc, ADC_CHANNEL_9, &raw);
        adc_oneshot_ll_disable_channel(ADC_UNIT_1);
        ESP_ERROR_CHECK(status);
        ESP_ERROR_CHECK(adc_cali_raw_to_voltage(cal, raw, &mv));
        sum += mv;
    }
    ESP_ERROR_CHECK(adc_cali_delete_scheme_curve_fitting(cal));
    ESP_ERROR_CHECK(adc_oneshot_del_unit(adc));
    const gpio_config_t input = {.pin_bit_mask=1ULL<<LISTEN, .mode=GPIO_MODE_INPUT};
    ESP_ERROR_CHECK(gpio_config(&input));
    return sum/64;
}
