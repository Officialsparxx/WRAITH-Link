// SPDX-License-Identifier: GPL-3.0-or-later
// Host-only first.c tests. Every pin and serial byte is modeled here.
#ifdef NDEBUG
#undef NDEBUG
#endif
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <stdbool.h>
#include <stdlib.h>

#define ESP_ERROR_CHECK(x) assert((x)==0)
#define pdMS_TO_TICKS(x) (x)
enum { PUMP_A=5, PUMP_B=15, SEND=9, LISTEN=10, ESP_OK=0, UART_NUM_0=0,
       SIG_GPIO_OUT_IDX=256, GPIO_FUNC9_OUT_SEL_M=511, GPIO_FUNC9_OUT_INV_SEL_M=512,
       GPIO_OUT_REG=10, GPIO_IN_REG, GPIO_ENABLE_REG, GPIO_FUNC9_OUT_SEL_CFG_REG,
       GPIO_FUNC5_OUT_SEL_CFG_REG, GPIO_FUNC15_OUT_SEL_CFG_REG, RATE=160 };

static const char *test;
static bool is(const char *s) { return !strcmp(s,test); }
static unsigned calls,armed,nfire,starts,position;
static bool routed,locked,off=true;
static uint32_t now=0xffe0a000u,begin,end,first,contact[180];
static int nevent;
static uint32_t cycles(void) {
    now+=nfire?RATE/4:RATE*3;
    return now;
}
static void at_rest(void) { assert(!routed&&!locked); }
static int idle_mv(bool initial) {
    assert(!routed && off && !nfire);
    return (initial ? is("startup") : is("idle")) ? 151 : 0;
}
static unsigned esp_rom_get_cpu_ticks_per_us(void) { return is("tick") ? 0 : RATE; }
static bool setup_clocked(uint32_t ticks) { assert(ticks==RATE && off); return !is("clock"); }
static bool pulse_config(void) { return true; }
static bool complete(void) {
    return !is("timer") && (!nfire || (int32_t)(now-end)>=2*RATE);
}
static bool sender_high(void) { return !is("sender") && (!routed || !nfire || (int32_t)(now-end)>=0); }
static bool line_high(void) { return is("high"); }
static unsigned stub_read(int reg) {
    if (reg==GPIO_ENABLE_REG) return 1<<9 | 1<<5 | 1<<15;
    if (reg==GPIO_OUT_REG) return 1<<9;
    if (reg!=GPIO_IN_REG) return SIG_GPIO_OUT_IDX;
    uint32_t elapsed=(now-first)/RATE;
    bool hi=(is("quiet_busy")&&!routed&&!nfire) || (is("warm_busy")&&routed&&!nfire);
    if (nfire && !is("no_echo")) {
        hi=(now-begin)>=3*RATE && (int32_t)(now-end)<6*RATE;
        if (is("collision") && elapsed>=250 && elapsed<300) hi=true;
        if (!routed) {
            int i=0;
            while (i<nevent && elapsed>=contact[i]) ++i;
            if (i&1) hi=true;
        }
    }
    return (unsigned)sender_high()<<9 | (unsigned)hi<<10;
}
#define REG_READ(x) stub_read(x)
static void route_timer(void) { assert(armed==2 && !routed && !nfire && !starts); routed=true; }
static void inhibit(void) { off=true; routed=false; }
static void pump_init(uint32_t start,uint32_t ticks) {
    assert(armed==2 && start==now && routed && ticks==RATE);
    assert(starts++==0);
}
static void pump(uint32_t t) { assert(routed && armed==2 && t<=now); off=false; }
static void lock_timing(void) { assert(routed&&!off&&!locked); locked=true; }
static void unlock_timing(void) { assert(locked&&!routed&&off); locked=false; }
static bool fire(unsigned length) {
    assert(locked && routed && armed==2 && complete() && nfire<25);
    if (is("refused")) return false;
    if (!nfire) first=now;
    begin=now;
    end=now+length*RATE;
    nfire++;
    return true;
}
static int uart_driver_install(int port,int n,int m,int k,void* q,int flags) {
    return port || n!=256 || m || k || q || flags;
}
static int uart_flush_input(int port) { return port; }
static int uart_read_bytes(int port,uint8_t *b,int n,int timeout) {
    static char line[80];
    static unsigned tag;
    assert(!port && n==1 && !routed && off && armed<2 && !nfire);
    if (!position) {
        assert(timeout==(armed?1500:180000));
        if (!armed) {
            tag=now;
#ifdef WL_PROBE
            const char *choose=is("other")?"DETACHED TRACE":"RIVIERA READ";
#else
            const char *choose=is("other")?"RIVIERA READ":"DETACHED TRACE";
#endif
            snprintf(line,sizeof line,"%s %08X\r",choose,tag+(int)is("tag"));
            if(is("app")) strcpy(line,"ATZ\r");
            if(is("pid")) strcpy(line,"0100\r");
        } else {
            snprintf(line,sizeof line,"ONE PID00 %08X %08X\r",tag,now+(int)is("wrong"));
            if(is("repeat")) strcpy(line,"ONE PID00 DEADBEEF DEADBEEF\r");
            if(is("blank")) strcpy(line,"\r");
        }
    } else assert(timeout==100);
    if ((!armed&&is("timeout")) || (armed&&is("slow")) ||
        (position==6 && is(armed?"short2":"short1"))) return 0;
    *b=(uint8_t)line[position++];
    calls++;
    return 1;
}
static int uart_get_buffered_data_len(int port,size_t *extra) {
    assert(!port && position);
    position=0;
    ++armed;
    *extra=is(armed==1?"extra1":"extra2");
    return 0;
}

void app_main(void);
static void reply(void) {
    const uint8_t frame[]={0x48,0x6b,0x10,0x41,0,0x08,0x10,0x80,0,0xbb};
    unsigned t=is("early")?5030:6000;
    contact[nevent++]=t;
    contact[nevent++]=t+=200;
    for(unsigned i=0;i<sizeof frame;i++) {
        unsigned b=frame[i]^(unsigned)(i==9 && is("crc"));
        for(int j=7;j>=0;--j)
            contact[nevent++]=t+=(((b>>j)&1)==(unsigned)(j%2==0)) ? 64 : 128;
    }
}
int main(int argc,char**argv) {
    assert(argc==3);
    test=argv[1];
    if(is("match")||is("early")||is("crc"))reply();
    app_main();
    assert(!routed&&!locked&&off&&starts<=1&&armed<=2&&nfire==(unsigned)atoi(argv[2]));
    return 0;
}
