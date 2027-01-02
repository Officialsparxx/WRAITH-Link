// SPDX-License-Identifier: GPL-3.0-or-later
// No board, real voltage, ECU or physical serial port. For host verification only.
#ifdef NDEBUG
#undef NDEBUG
#endif
#include "ELMduino.h"
#include <assert.h>
extern "C" void adapter_reset(void);
extern "C" const char *adapter_id(void);

static void case_for(char protocol) {
    adapter_reset();
    Stream stream;
    ELM327 client;
    bool setup = client.begin(stream, false, 1000, protocol);
    bool claimed = client.connected;
    int init_end = static_cast<int>(stream.count);
    float voltage = 0;
    float rpm = 0;
    int n = 0;
    do {
        if (++n > 256) abort();
        voltage = client.batteryVoltage();
    } while (client.nb_rx_state == ELM_GETTING_MSG);
    int vstate = client.nb_rx_state;
    uint32_t support = 0;
    n = 0;
    do {
        if (++n > 256) abort();
        support = client.supportedPIDs_1_20();
    } while (client.nb_rx_state == ELM_GETTING_MSG);
    int pstate = client.nb_rx_state;
    float module = 0;
    n = 0;
    do {
        if (++n > 256) abort();
        module = client.ctrlModVoltage();
    } while (client.nb_rx_state == ELM_GETTING_MSG);
    int mstate = client.nb_rx_state;
    n = 0;
    do {
        if (++n > 256) abort();
        rpm = client.rpm();
    } while (client.nb_rx_state == ELM_GETTING_MSG);
    int rstate = client.nb_rx_state;
    printf("%s protocol=%c begin=%d connected=%d voltage=%.1f status=%d "
           "PID00=%08X status=%d module=%.1f status=%d rpm=%.1f status=%d\n"
           "  startup %.*s  read %s\n", adapter_id(), protocol, setup, claimed,
           voltage, vstate, static_cast<unsigned>(support), pstate, module, mstate, rpm, rstate,
           init_end, stream.commands, stream.commands + init_end);
    const bool vbat = strstr(adapter_id(), "VBAT-SIM") != nullptr;
    const bool ecu = strstr(adapter_id(), "WRAITH-Link SIM") != nullptr;
    const char *prefix = "AT D|AT Z|AT E0|AT S0|AT AL|AT ST 00|";
    const char *select = protocol=='2' ? "AT TP A2|" :
        (ecu ? "AT SP A0|0100|" : "AT SP A0|0100|AT SP 0|");
    assert(static_cast<size_t>(init_end) == strlen(prefix)+strlen(select));
    assert(!strncmp(stream.commands, prefix, strlen(prefix)));
    assert(!strncmp(stream.commands+strlen(prefix), select, strlen(select)));
    assert(setup && claimed);
    assert((vbat && vstate==ELM_SUCCESS && voltage>12.59f && voltage<12.61f) ||
           (!vbat && vstate==ELM_GENERAL_ERROR && voltage==0));
    assert(pstate == (ecu ? ELM_SUCCESS : ELM_UNABLE_TO_CONNECT));
    assert(support == (ecu ? 0x08108000u : 0u));
    assert(mstate == ELM_GENERAL_ERROR && module == 0);
    assert(rstate == (ecu ? ELM_SUCCESS : ELM_UNABLE_TO_CONNECT));
    assert(rpm == (ecu ? 1726.0f : 0.0f));
    assert(!strcmp(stream.commands + init_end, "AT RV|01001|01421|010C1|"));
}
int main() { case_for('2'); case_for('0'); }
