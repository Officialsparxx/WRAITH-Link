// SPDX-License-Identifier: GPL-3.0-or-later
// Offline safety, transcript and monitor tests. Run with and without -DWL_TEST_PEER.
#include <stdlib.h>
#include "../firmware/main/monitor.h"

static unsigned checks, requests;
#define CHECK(x) do { ++checks; if (!(x)) { fprintf(stderr,"%d: %s\n",__LINE__,#x); exit(1); } } while (0)
static WlElm s;
static const uint8_t reply[] = {0x48,0x6b,0x10,0x41,0,8,0x10,0x80,0,0xbb};
static const char *full = "48 6B 10 41 00 08 10 80 00 BB\r";
#ifdef WL_TEST_PEER
static int damage;
bool wl_sample(WlRead which, uint8_t data[12], size_t *n) {
    ++requests;
    CHECK(which == WL_SUPPORT);
    *n = sizeof reply;
    memcpy(data,reply,*n);
    if (damage == 1) return false;
    if (damage == 2) *n = 13;
    if (damage == 3) data[9] ^= 1;
    if (damage >= 4) {
        data[damage-4] ^= 1;
        data[9] = wl_crc(data, 9);
    }
    return true;
}
#endif
static void command(const char *cmd, const char *want) {
    for (; *cmd; ++cmd) CHECK(!wl_feed(&s, (uint8_t)*cmd));
    const char *answer = wl_feed(&s,'\r');
    if (want && (!answer || strcmp(answer,want))) {
        fprintf(stderr,"got [%s] expected [%s]\n",answer ? answer : "(none)",want);
        exit(1);
    }
    CHECK((answer == NULL) == (want == NULL));
}

static void lines(void) {
    wl_init(&s);
    command("ATZ", "ATZ\r" WL_ID "\r>");
    CHECK(!wl_feed(&s,'\n'));
    command("ati", "ati\r" WL_ID "\r>");
    command("At @1", "At @1\r" WL_DESC "\r>");
    command("ATE0", "ATE0\rOK\r>");
    command("at l 1","OK\r\n>");
    command("ATI",WL_ID "\r\n>");
    command("ATL0","OK\r>");
    command("ATM0","OK\r>");
    command("ATSP0","OK\r>");
    command("ATDPN","A0\r>");
    command("ATDP","AUTO\r>");
    command("ATMA","?\r>");
    // These auto-selection spellings must clear any prior A2/forced selection.
    command("ATTPA2","OK\r>");
    command("ATDPN","A2\r>");
    command("at sp a0","OK\r>");
    command("ATDPN","A0\r>");
    command("ATDP","AUTO\r>");
    command("ATMA","?\r>");
    command("ATSP2","OK\r>");
    command("ATSP0A","OK\r>");
    command("ATDPN","A0\r>");
    command("ATMA","?\r>");
    command("ATSPA00","?\r>");
    command("ATSP0A1","?\r>");
    command("ATSPA0ATMA","?\r>");
    command("ATSP00","?\r>");
    command("ATDPN","?\r>");
    CHECK(!s.monitor && !requests);
    command("ATSP6","?\r>");
    command("ATDPN","?\r>");
    command("0100","UNABLE TO CONNECT\r>");
    CHECK(!requests);
    command("at tp 2","OK\r>");
    command("ATDPN","2\r>");
    command("ATDP","SAE J1850 VPW\r>");
#ifdef WL_BENCH_VBAT
    CHECK(strstr(WL_ID, " VBAT-SIM"));
    command("AT RV","12.6V\r>");
    command("atrv","12.6V\r>");
    command("ATZ", WL_ID "\r>");
    command("AT RV","AT RV\r12.6V\r>");
    command("ATE0","ATE0\rOK\r>");
    command("ATL1","OK\r\n>");
    command("ATRV","12.6V\r\n>");
    command("ATL0","OK\r>");
    command("ATDPN","A0\r>");
    command("AT@1", WL_DESC "\r>");
#else
    CHECK(!strstr(WL_ID, "VBAT-SIM"));
    command("AT RV","?\r>");
    command("atrv","?\r>");
#endif
    const char *bad[] = {"", " ", "ATCV1260", "ATCV0000", "ATRV1", "ATRV12.6", "0142",
        "01421", "ATRV0100", "ATVBAT", "ATVOLT", "ATIGN", "ATM1", "ATBRD23", "ATSHAABBCC",
        "ATCRA7E8", "ATFCSD", "ATCAF1", "ATD0", "STI", "04", "03", "09 02", "0100 2",
        "01", "01000", "41 00 FF FF FF FF", "010000", "0100ATZ", "0100\x7f", "AT>P", "AT\tZ"};
    for (size_t i = 0; i < sizeof bad/sizeof *bad; ++i) command(bad[i],"?\r>");
    CHECK(!requests);
    for (int i = 0; i < 256; ++i) {
        if (i == 32 || i == '\r') continue;
        CHECK(!wl_feed(&s,'0') && !wl_feed(&s, (uint8_t)i));
        command("100","?\r>");
    }
    for (int i = 0; i < 5000; ++i) CHECK(!wl_feed(&s,' '));
    command("0100","?\r>");
    CHECK(!requests);
    CHECK(!wl_feed(&s,'A') && !wl_feed(&s,0));
    command("T Z","?\r>");
    command("ATI",WL_ID "\r>");
    command("ATTP0","OK\r>");
#ifdef WL_TEST_PEER
    command("01 00","41 00 08 10 80 00\r>");
    command("ATDPN","A2\r>");
    command("ATDP","AUTO, SAE J1850 VPW\r>");
    command("ATH1","OK\r>");
    command("ATS0","OK\r>");
    command("01001","486B10410008108000BB\r>");
    CHECK(requests == 2);
    command("", "?\r>");
    CHECK(requests == 2);
    for (damage=1;damage<=8;++damage)
        command("0100",damage==1 ? "UNABLE TO CONNECT\r>" : "DATA ERROR\r>");
    damage=0;
#else
    command("01 00","UNABLE TO CONNECT\r>");
    command("010C1","UNABLE TO CONNECT\r>");
    command("ATDPN","A0\r>");
    CHECK(!requests);
#endif
    command("ATPC","OK\r>");
    command("ATDPN","A0\r>");
    command("ATD","OK\r>");
    command("ATI","ATI\r" WL_ID "\r>");
    command("ATWS","ATWS\r" WL_ID "\r>");
}

static WlMonitor r;
static uint32_t t;
static unsigned records;
static char saved[128];
static void init_rx(void) {
    wl_init(&s);
    command("ATE0","ATE0\rOK\r>");
    command("ATH1","OK\r>");
    command("ATSP2","OK\r>");
    command("ATMA",NULL);
    CHECK(s.monitor && !wl_feed(&s,'\n'));
    t = UINT32_MAX - 80000;
    wl_begin(&r,160,t,false);
    records=0;
}
static void sample(bool high, unsigned delta) {
    t += 160u*delta;
    const char *line = wl_watch(&r,&s,t,high);
    if (line) { snprintf(saved,sizeof saved,"%s",line); ++records; }
}
static void hold(bool high, int us) { while (us-- > 0) sample(high,1); }
static void send_frame(const uint8_t *data, int n, int gap, int sof, int small, int large, int miss) {
    // wl_begin sampled idle at t=0. The next sample is at t=1.
    hold(false,gap-1);
    hold(true,sof);
    for (int bit=0;bit<8*n;++bit) {
        bool active = (bit & 1) != 0;
        bool one = (data[bit/8] & (128u >> (bit%8))) != 0;
        int width = one == active ? small : large;
        if (bit == miss) { sample(active,25); width-=25; }
        hold(active,width);
    }
    hold(false,241);
}
static void receive(void) {
    unsigned previous = requests;
    init_rx();
    send_frame(reply,10,281,200,64,128,-1);
    CHECK(records == 1 && !strcmp(saved,full));
    CHECK(t<UINT32_MAX/2);
    send_frame(reply,10,100,200,64,128,-1);
    CHECK(records == 2 && !strcmp(saved,full));
    CHECK(!strcmp(wl_feed(&s,'\r'),"STOPPED\r>") && !s.monitor);
    CHECK(!wl_observed(&s,reply,10));
#ifndef WL_TEST_PEER
    command("0100","UNABLE TO CONNECT\r>");
#endif
    command("ATMA",NULL);
    CHECK(!strcmp(wl_feed(&s,'x'),"STOPPED\r>"));
    command("0100",NULL);
    CHECK(previous==requests);
    command("ATH0","OK\r>");
    command("ATS0","OK\r>");
    command("ATL1","OK\r\n>");
    command("ATMA",NULL);
    CHECK(!strcmp(wl_observed(&s,reply,10),"410008108000\r\n"));
    uint8_t arbitrary[5]={0xaa,0xbb,0xcc,0xdd,0};
    arbitrary[4]=wl_crc(arbitrary,4);
    CHECK(!wl_observed(&s,arbitrary,5));
    init_rx();
    CHECK(wl_observed(&s,arbitrary,5));
    for (int i=0;i<80;i++) {
        uint8_t data[10];
        memcpy(data,reply,10);
        data[i/8] ^= (1u << (i%8));
        send_frame(data,10,300,200,64,128,-1);
        CHECK(!records);
        send_frame(reply,10,300,200,64,128,i);
        CHECK(!records);
    }
    for (int i=0;i<8;i++) {
        init_rx();
        send_frame(reply,10,i==0?280:281,i==1?163:i==2?240:200,
                   i==3?34:i==4?97:64,i==5?96:i==6?164:i==7?200:128,-1);
        if (records) fprintf(stderr, "Rejected-case index %d produced %s\n",i,saved);
        CHECK(!records);
    }
    init_rx();
    send_frame(reply,10,281,164,35,97,-1);
    send_frame(reply,10,300,239,96,163,-1);
    CHECK(records==2);
    init_rx();
    uint8_t long_frame[13]={0};
    long_frame[12]=wl_crc(long_frame,12);
    send_frame(long_frame,13,300,200,64,128,-1);
    CHECK(!records);
    hold(true,310);
    hold(false,300);
    send_frame(reply,10,300,200,64,128,-1);
    CHECK(records==1 && previous==requests);
}

int main(void) {
    lines();
    receive();
    printf("%s  %u checks. 80 corrupt frames and 80 sampling gaps rejected. Synthetic callbacks %u.\n",
           WL_ID,checks,requests);
    return 0;
}
