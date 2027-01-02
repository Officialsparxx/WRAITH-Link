// SPDX-License-Identifier: GPL-3.0-or-later
// Host stand-ins for the exact S3 entry point. No serial port or device.
#pragma once
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define CONFIG_IDF_TARGET_ESP32S3 1
#define CONFIG_APP_BUILD_TYPE_PURE_RAM_APP 1
#define CONFIG_FREERTOS_UNICORE 1
#define CONFIG_ESP_CONSOLE_UART_DEFAULT 1
#define CHECK(x) do { if (!(x)) { fprintf(stderr,"failed %d: %s\n",__LINE__,#x); exit(2); } } while (0)
#define ESP_ERROR_CHECK(x) CHECK((x)==0)
#define pdMS_TO_TICKS(ms) (ms)
#define REG_READ(reg) pin_level()
#define UART_LL_GET_HW(n) (n)

enum { UART_NUM_0=0, GPIO_MODE_INPUT=1, GPIO_MODE_OUTPUT=2, TICKS=160 };
typedef struct { uint64_t pin_bit_mask; unsigned mode; } gpio_config_t;
static unsigned latch, pins, entropy, stage, start, now, index_in, nedge, commands, records, timeout_seen;
static uint32_t edge[200];
static const char *scenario;
static bool mode(const char *x) {return strcmp(scenario,x)==0;}
static int gpio_set_level(unsigned pin,unsigned v) {
    CHECK(!pins && !commands);
    CHECK((pin==9 && v==1) || ((pin==5 || pin==15) && v==0));
    CHECK(!(latch & (1u<<pin)));
    latch |= 1u<<pin;
    return 0;
}
static int gpio_config(const gpio_config_t *cfg) {
    CHECK(latch==((1u<<9)|(1u<<5)|(1u<<15)));
    if (!pins) CHECK(cfg->pin_bit_mask==latch && cfg->mode==GPIO_MODE_OUTPUT);
    else CHECK(pins==1 && entropy==3 && cfg->mode==GPIO_MODE_INPUT && cfg->pin_bit_mask==(1u<<10));
    ++pins;
    return 0;
}
static void regi2c_saradc_enable(void){ CHECK(pins==1 && !entropy); ++entropy; }
static void bootloader_random_disable(void){ CHECK(entropy==1); ++entropy; }
static void regi2c_saradc_disable(void){ CHECK(entropy==2); ++entropy; }
static unsigned esp_rom_get_cpu_ticks_per_us(void) {return TICKS;}
static int uart_driver_install(int port,int n,int m,int len,void *q,int flags) {
    CHECK(!port && n>=256 && !m && !len && !q && !flags && pins==2 && !stage);
    ++stage;
    return 0;
}
static int uart_wait_tx_done(int port,int timeout){ CHECK(!port && timeout>0 && stage==1); ++stage; return 0;}
static int uart_set_baudrate(int port,int baud){ CHECK(!port && baud==38400 && stage==2); ++stage; return 0;}
static int uart_flush_input(int port){ CHECK(!port && stage==3); ++stage; return 0;}
static int uart_write_bytes(int port,const char *line,size_t n) {
    CHECK(!port && n==strlen(line) && stage==4);
    ++commands;
    printf("UART %s\n",line);
    return (int)n;
}
static unsigned uart_ll_get_txfifo_len(int port) { CHECK(!port); return mode("full") ? 1u : 128u; }
static int uart_tx_chars(int port,const char *line,size_t n) {
    CHECK(!port && n==strlen(line) && stage==4 && n<40);
    ++records;
    printf("FRAME %s\n",line);
    return (int)n;
}
static int uart_read_bytes(int port,uint8_t *data,int n,unsigned timeout) {
    CHECK(!port && n==1 && stage==4);
    if (!timeout) {
        if (now<15000) return 0;
        *data='\r';
        return 1;
    }
    static const char stream[]="ATZ\rATI\rATE0\rATL0\rATS1\rATH1\rATTP2\rATMA\r0100\rATPC\rATZ\rATI\r";
    if (mode("timeout") && !timeout_seen && index_in==2) {++timeout_seen;return 0;}
    if (!stream[index_in]) return -1;
    *data=(uint8_t)stream[index_in++];
    return 1;
}
static uint32_t esp_cpu_get_cycle_count(void) {
    ++now;
    if (mode("gap") && now==990) now+=29;
    CHECK(now<20000);
    return 0xffff0000u+now*TICKS;
}
static uint32_t pin_level(void) {
    while (start<nedge && edge[start]<=now) ++start;
    return (start & 1u)<<10;
}
void app_main(void);
int main(int argc,char **argv) {
    if (argc!=2) return 3;
    scenario=argv[1];
    uint8_t data[]={0x48,0x6b,0x10,0x41,0,8,0x10,0x80,0,0xbb};
    if (mode("badcrc")) data[9]^=1;
    unsigned t=710;
    edge[nedge++]=t;
    t+=200;
    edge[nedge++]=t;
    for (int i=0;i<80;i++) {
        bool bit=(data[i/8]&(128u>>(i%8)))!=0;
        t+=bit==((i&1)!=0) ? 64u : 128u;
        edge[nedge++]=t;
    }
    if (mode("quiet")) nedge=0;
    app_main();
    CHECK(stage==4 && pins==2 && commands==12);
    CHECK(records==(unsigned)(mode("ok")||mode("timeout")));
    return 0;
}
