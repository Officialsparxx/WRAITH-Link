// SPDX-License-Identifier: GPL-3.0-or-later
// Model GPIO, a clock, the UART and a responder. No USB device is accessed.
// Only included by the native host test. The S3 build excludes this file.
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

static const uint8_t responses[17][11]={
    {8, 0x48, 0x6B, 0x10, 0x41, 0x0C, 0x00, 0x00, 0x53},
    {7, 0x48, 0x6B, 0x10, 0x41, 0x05, 0x3D, 0x5B},
    {7, 0x48, 0x6B, 0x10, 0x41, 0x11, 0x17, 0x97},
    {7, 0x48, 0x6B, 0x10, 0x41, 0x0B, 0x63, 0xCC},
    {7, 0x48, 0x6B, 0x10, 0x41, 0x0F, 0x3C, 0x84},
    {8, 0x48, 0x6B, 0x10, 0x41, 0x10, 0x00, 0x00, 0x41},
    {7, 0x48, 0x6B, 0x10, 0x41, 0x04, 0x00, 0xDC},
    {7, 0x48, 0x6B, 0x10, 0x41, 0x0D, 0x00, 0xCA},
    {7, 0x48, 0x6B, 0x10, 0x41, 0x0E, 0x80, 0x38},
    {7, 0x48, 0x6B, 0x10, 0x41, 0x06, 0x7D, 0x9C},
    {7, 0x48, 0x6B, 0x10, 0x41, 0x07, 0x83, 0x09},
    {8, 0x48, 0x6B, 0x10, 0x41, 0x03, 0x01, 0x00, 0x99},
    {7, 0x48, 0x6B, 0x10, 0x41, 0x13, 0x03, 0xB6},
    {8, 0x48, 0x6B, 0x10, 0x41, 0x14, 0x5A, 0xFF, 0x1F},
    {8, 0x48, 0x6B, 0x10, 0x41, 0x15, 0x58, 0xFF, 0x08},
    {7, 0x48, 0x6B, 0x10, 0x41, 0x1C, 0x01, 0x2F},
    {10, 0x48, 0x6B, 0x10, 0x41, 0x01, 0x00, 0x07, 0x65, 0x00, 0xE8},
};
static const char *name;
static unsigned limit, at, count, tries, pumps, position, op, idx, tag, total;
static bool routed, locked, off=true, glitch;
static uint32_t now=0xfffe4567u, begin, end, first, contact[100];
static unsigned nevent;
static bool test(const char *s) { return !strcmp(name,s); }
static bool fault(const char *s) { return idx==at && test(s); }

static uint8_t stub_crc(uint8_t *bytes,unsigned n) {
    unsigned r=255;
    for (unsigned i=0;i<n;++i)
        for (unsigned bit=128;bit;bit>>=1)
            r=((r<<1)&255)^(((!!(r&128))!=(!!(bytes[i]&bit)))?29:0);
    return (uint8_t)(255^r);
}

static void reply(void) {
    assert(idx>0 && idx<=limit);
    uint8_t data[11];
    unsigned n=responses[idx-1][0];
    memcpy(data,responses[idx-1]+1,n);
    assert(stub_crc(data,n-1)==data[n-1]);
    if(fault("source")) data[2]=0x18;
    if(fault("pid")) data[4]=0;
    if(fault("service")) data[3]=0x42;
    if(fault("motion")) data[5]=1;
    if(fault("short")) --n;
    if(fault("long")) ++n;
    data[n-1]=stub_crc(data,n-1)^(int)fault("crc");
    nevent=0;
    if(fault("silent"))return;
    unsigned elapsed=(end-first)/RATE;
    unsigned t=elapsed+(fault("early")?280:fault("late")?119850:12612);
    contact[nevent++]=t;
    if(fault("stuck"))return;
    bool measured=test("measured");
    contact[nevent++]=t+=fault("sof")?154:measured?198:200;
    for(unsigned i=0;i<n;++i) {
        for(int j=7;j>=0;--j) {
            bool small=((data[i]>>j)&1)==(unsigned)(j%2==0);
            unsigned w=small?(measured?63:64):(measured?125:128);
            if(fault("symbol") && i==1 && j==4) w=20;
            contact[nevent++]=t+=w;
        }
    }
}
static uint32_t cycles(void) {
    if(count==2 && fault("gap") && !glitch) { now+=RATE*30; glitch=true; }
    now+=count ? RATE/4 : RATE*3;
    return now;
}
static void at_rest(void){ assert(!routed&&!locked); }
static int idle_mv(bool startup){
    assert(!routed&&off&&!count);
    return (startup?test("startup"):fault("idle"))?151:0;
}
static unsigned esp_rom_get_cpu_ticks_per_us(void){ return test("tick")?0:RATE; }
static bool setup_clocked(uint32_t ticks){assert(ticks==RATE&&off);return !test("clock");}
static bool complete(void){return !test("timer") && (!count || (int32_t)(now-end)>=2*RATE);}
static bool sender_high(void){return !test("sender") && (!routed||!count||(int32_t)(now-end)>=0);}
static bool line_high(void){ return test("high"); }
static unsigned stub_read(int reg) {
    if(reg==GPIO_ENABLE_REG) return 1<<9|1<<5|1<<15;
    if(reg==GPIO_OUT_REG) return 1<<9;
    if(reg!=GPIO_IN_REG) return SIG_GPIO_OUT_IDX;
    uint32_t elapsed=(now-first)/RATE;
    bool hi=(fault("quiet_busy")&&!routed&&!count)||(fault("warm_busy")&&routed&&!count);
    if(count&&!fault("no_echo")) {
        hi=now-begin>=3*RATE && (int32_t)(now-end)<6*RATE;
        if(fault("collision") && elapsed>=250 && elapsed<300) hi=true;
        if(!routed) {
            unsigned i=0;
            while(i<nevent && elapsed>=contact[i]) ++i;
            if(i&1) hi=true;
        }
    }
    return ((unsigned)sender_high()<<9)|((unsigned)hi<<10);
}
#define REG_READ(x) stub_read(x)
static void route_timer(void){
    assert(!routed && !count && op==idx*2+1 && idx==pumps+1);
    routed=true;
}
static void inhibit(void){ off=true;routed=false; }
static void pump_init(uint32_t start,uint32_t ticks){
    assert(start==now&&routed&&ticks==RATE&&idx==pumps+1);
    ++pumps;
}
static void pump(uint32_t t){ assert(routed&&op==idx*2+1&&now-t<=RATE*2);off=false; }
static void lock_timing(void){assert(routed&&!off&&!locked);locked=true;}
static void unlock_timing(void){assert(locked&&!routed&&off);locked=false;}
static bool fire(unsigned length) {
    assert(locked && routed && op==idx*2+1 && complete() && count<25);
    if(fault("refused"))return false;
    if(!count) {
        assert(idx==tries+1 && length==200 && idx<=limit);
        ++tries;
        first=now;
    }
    begin=now;
    end=now+length*RATE;
    ++count; ++total;
    if(count==25) reply();
    return true;
}
static int uart_driver_install(int port,int n,int m,int k,void* q,int flags){
    return port||n!=256||m||k||q||flags;
}
static int uart_flush_input(int port){return port;}
static int uart_read_bytes(int port,uint8_t *b,int n,int timeout) {
    static char line[80];
    assert(!port && n==1 && !routed && off && op<1+2*limit);
    if(!position) {
        assert(timeout==(op==0?180000:op%2?5000:1500));
        if(!op) {
            tag=now;
            snprintf(line,sizeof line,"RIVIERA SNAP %08X %02u\r",tag+(int)test("tag"),test("cap")?18:limit);
            if(test("other"))strcpy(line,"RIVIERA READ 00000000\r");
            if(test("elm"))strcpy(line,"010C\r");
        } else if(op%2) {
            assert(!idx||count==25);
            count=0;
            ++idx;
            snprintf(line,sizeof line,"CHECK %08X %u\r",tag,idx-(unsigned)fault("repeat"));
        } else {
            snprintf(line,sizeof line,"READ %08X %u %08X\r",tag,idx,now+(int)fault("wrong"));
        }
    } else assert(timeout==100);
    if(test("timeout")||(op%2&&fault("lost"))||(!(op%2)&&fault("late_ack"))||
       (position==5&&fault("runt"))) return 0;
    *b=(uint8_t)line[position++];
    return 1;
}
static int uart_get_buffered_data_len(int port,size_t *extra) {
    assert(!port&&position);
    position=0;
    *extra=test("extra0")||(op%2?fault("extra1"):fault("extra2"));
    ++op;
    return 0;
}

void app_main(void);
int main(int argc,char **argv) {
    assert(argc==4);
    name=argv[1];at=(unsigned)atoi(argv[2]);limit=(unsigned)atoi(argv[3]);
    assert(limit==3||limit==17);
    app_main();
    unsigned consumed_before=total, ops_before=op;
    app_main();
    assert(total==consumed_before && op==ops_before);
    assert(!routed&&!locked&&off&&pumps<=limit&&tries<=limit&&total<=25*limit);
    fprintf(stderr,"attempts %u pulses %u pumps %u commands %u\n",tries,total,pumps,op);
    return 0;
}
