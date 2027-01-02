// SPDX-License-Identifier: GPL-3.0-or-later
// Single-owner ESP32-S3 RMT channel 0, ESP-IDF 5.5.3. No ISR, DMA or loop.
// Configure and exercise it internally while GPIO9 stays on the high GPIO latch.
// A running peripheral finishes one active-low segment, then returns high.
// It cannot queue the next active phase. This does not protect against a
// failed peripheral, lost clock, analog fault or wiring mistake.
#pragma once
#include "esp_private/periph_ctrl.h"
#include "esp_private/esp_clk.h"
#include "esp_rom_gpio.h"
#include "hal/rmt_ll.h"
#include "soc/gpio_sig_map.h"
#include "soc/soc_caps.h"

extern volatile uint32_t RMTMEM[SOC_RMT_MEM_WORDS_PER_CHANNEL];

static inline bool complete(void) {
    uint32_t status = rmt_ll_tx_get_interrupt_status_raw(&RMT, 0);
    return (status & (RMT_LL_EVENT_TX_DONE(0) | RMT_LL_EVENT_TX_ERROR(0))) ==
        RMT_LL_EVENT_TX_DONE(0);
}

static inline bool pulse_config(void) {
    return rmt_ll_tx_is_idle_enabled(&RMT, 0) && rmt_ll_tx_get_idle_level(&RMT, 0) == 1 &&
           !rmt_ll_tx_is_loop_enabled(&RMT, 0) && !RMT.chnconf0[0].mem_tx_wrap_en_chn &&
           rmt_ll_tx_get_channel_clock_div(&RMT, 0) == 40 &&
           rmt_ll_tx_get_mem_blocks(&RMT, 0) == 1 &&
           RMT.sys_conf.sclk_active && RMT.sys_conf.sclk_sel == 3;
}

static inline bool fire(unsigned width) {
    if ((width != 200 && width != 128 && width != 64) || !pulse_config()) return false;
    // One 1 MHz active segment, then 2 us high and an end marker.
    uint32_t word = width | (2u << 16) | (1u << 31);
    rmt_ll_tx_reset_pointer(&RMT, 0);
    rmt_ll_clear_interrupt_status(&RMT, RMT_LL_EVENT_TX_MASK(0) | RMT_LL_EVENT_TX_ERROR(0));
    RMTMEM[1] = 0;
    RMTMEM[0] = word;
    if (RMTMEM[1] || RMTMEM[0] != word) return false;
    rmt_ll_tx_start(&RMT, 0);
    return true;
}

static bool setup_clocked(uint32_t tick) {
    if (esp_clk_xtal_freq() != 40000000) return false;
    PERIPH_RCC_ATOMIC() {
        rmt_ll_enable_bus_clock(0, true);
        rmt_ll_reset_register(0);
    }
    rmt_ll_enable_periph_clock(&RMT, true);
    rmt_ll_mem_force_power_on(&RMT);
    rmt_ll_enable_mem_access_nonfifo(&RMT, true);
    rmt_ll_enable_interrupt(&RMT, UINT32_MAX, false);
    rmt_ll_clear_interrupt_status(&RMT, UINT32_MAX);
    rmt_ll_set_group_clock_src(&RMT, 0, RMT_CLK_SRC_XTAL, 1, 1, 0);
    rmt_ll_enable_group_clock(&RMT, true);
    rmt_ll_tx_clear_sync_group(&RMT);
    rmt_ll_tx_set_channel_clock_div(&RMT, 0, 40);
    rmt_ll_tx_set_mem_blocks(&RMT, 0, 1);
    rmt_ll_tx_enable_carrier_modulation(&RMT, 0, false);
    rmt_ll_tx_fix_idle_level(&RMT, 0, 1, true);
    rmt_ll_tx_enable_loop(&RMT, 0, false);
    rmt_ll_tx_enable_loop_count(&RMT, 0, false);
    rmt_ll_tx_enable_wrap(&RMT, 0, false);
    rmt_ll_tx_reset_channels_clock_div(&RMT, 1);
    // Timing plausibility while all outputs remain disconnected from RMT.
    const unsigned lengths[3] = {64, 128, 200};
    for (int i = 0; i < 3; ++i) {
        uint32_t start = esp_cpu_get_cycle_count();
        if (!fire(lengths[i])) return false;
        while (!complete())
            if (esp_cpu_get_cycle_count() - start > (lengths[i] + 20) * tick) return false;
        uint32_t elapsed = (esp_cpu_get_cycle_count() - start) / tick;
        if (elapsed < lengths[i] || elapsed > lengths[i] + 20) return false;
    }
    return pulse_config();
}

static inline void route_timer(void) {
    esp_rom_gpio_connect_out_signal(SEND, RMT_SIG_OUT0_IDX, false, false);
}

static inline void inhibit(void) {
    // GPIO latch is always high, including while RMT owns the pad.
    REG_WRITE(GPIO_OUT_W1TS_REG, 1u << SEND);
    esp_rom_gpio_connect_out_signal(SEND, SIG_GPIO_OUT_IDX, false, false);
    REG_WRITE(GPIO_OUT_W1TC_REG, (1u << PUMP_A) | (1u << PUMP_B));
}
