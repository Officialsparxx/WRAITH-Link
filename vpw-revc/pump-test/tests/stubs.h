// Just enough of ESP-IDF for pump.c to compile on a PC.
#pragma once
#include <stdint.h>
#include <stdio.h>
typedef int esp_err_t, gpio_num_t, adc_channel_t, adc_oneshot_unit_handle_t, adc_cali_handle_t;
typedef enum { GPIO_MODE_INPUT, GPIO_MODE_OUTPUT } gpio_mode_t;
typedef struct { uint64_t pin_bit_mask; gpio_mode_t mode; } gpio_config_t;
typedef struct { int atten, bitwidth; } adc_oneshot_chan_cfg_t;
typedef struct { int unit_id; } adc_oneshot_unit_init_cfg_t;
typedef struct { int unit_id, chan, atten, bitwidth; } adc_cali_curve_fitting_config_t;
enum { ADC_ATTEN_DB_12, ADC_BITWIDTH_12, ADC_UNIT_1, ADC_CHANNEL_3 = 3, ADC_CHANNEL_8 = 8, ADC_CHANNEL_9, UART_NUM_0 = 0, portMAX_DELAY = -1 };
enum { GPIO_OUT_W1TS_REG = 1, GPIO_OUT_W1TC_REG, GPIO_IN_REG };
#define ESP_ERROR_CHECK(x) do { if (x) { puts("FAIL esp error"); exit(1); } } while (0)
#define pdMS_TO_TICKS(x) (x)
#define REG_WRITE(r, v) reg_write(r, v)
#define REG_READ(r) reg_read(r)
void reg_write(int, uint32_t); uint32_t reg_read(int);
esp_err_t gpio_set_level(int, int); int gpio_get_level(int); esp_err_t gpio_config(const gpio_config_t *);
esp_err_t gpio_pullup_en(int); esp_err_t gpio_pullup_dis(int); esp_err_t gpio_pulldown_en(int); esp_err_t gpio_pulldown_dis(int);
uint32_t esp_cpu_get_cycle_count(void); uint32_t esp_rom_get_cpu_ticks_per_us(void); void vTaskDelay(int);
void adc_oneshot_ll_disable_channel(int unit);
void regi2c_saradc_enable(void); void regi2c_saradc_disable(void); void bootloader_random_disable(void);
esp_err_t adc_cali_delete_scheme_curve_fitting(int cal);
esp_err_t adc_oneshot_del_unit(int unit);
esp_err_t adc_oneshot_config_channel(int, int, const adc_oneshot_chan_cfg_t *);
esp_err_t adc_oneshot_read(int, int, int *); esp_err_t adc_cali_raw_to_voltage(int, int, int *);
int uart_read_bytes(int, uint8_t *, int, int);
#define adc_oneshot_new_unit(c, h) ((void)(c), *(h) = 1, 0)
#define adc_cali_create_scheme_curve_fitting(c, h) ((void)(c), *(h) = 1, 0)
#define uart_driver_install(a, b, c, d, e, f) 0
#define uart_flush_input(a) 0
#define portDISABLE_INTERRUPTS() ((void)0)
#define portENABLE_INTERRUPTS() ((void)0)
void esp_rom_delay_us(uint32_t);
