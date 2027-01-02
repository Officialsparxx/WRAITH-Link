// SPDX-License-Identifier: GPL-3.0-or-later
// Sample both digital pads in the same input-register read. No UART writes
// inside the acquisition. A bounded trace cannot delay sending through I/O.
#pragma once
enum { EDGE_LIMIT = 768 };
typedef struct { uint32_t tick, state; } Event;
static Event observed[EDGE_LIMIT];
static unsigned saved, dropped, previous;

#ifdef WL_TIMER
// These replacements make it impossible for run_once to route the peripheral
// to a pad or clock either supply pin in this build. Idle latches stay selected.
static inline void no_route(void) {}
static inline void no_clock(uint32_t now) { (void)now; }
static inline void no_pump(uint32_t start, uint32_t ticks) { (void)start; (void)ticks; }
#define route_timer no_route
#define inhibit no_route
#define pump no_clock
#define pump_init no_pump
#endif

static inline bool sample_line(void);
#define line_high sample_line
#include "run.h"
#undef line_high

static inline bool sample_line(void) {
    uint32_t pins = REG_READ(GPIO_IN_REG);
    bool rx_pin = (pins >> LISTEN) & 1;
    if (!fired) return rx_pin;
    unsigned state = (((pins >> SEND) & 1) ^ 1) | ((unsigned)rx_pin << 1);
#ifdef WL_TIMER
    // Third bit is the *internal* timer busy indication. It includes the
    // two extra microseconds at idle. Never present it as an electrical echo.
    const bool simulated = !complete();
    state |= (unsigned)simulated << 2;
#endif
    if (state != previous) {
        const uint32_t when = cycles() - origin;
        if (saved < EDGE_LIMIT) observed[saved++] = (Event){when, state};
        else ++dropped;
        previous = state;
    }
#ifdef WL_TIMER
    return simulated;
#else
    return rx_pin;
#endif
}

static bool pins_inhibited(void) {
    uint32_t bits = (1u<<SEND) | (1u<<PUMP_A) | (1u<<PUMP_B);
    uint32_t select = GPIO_FUNC9_OUT_SEL_M | GPIO_FUNC9_OUT_INV_SEL_M;
    return (REG_READ(GPIO_ENABLE_REG) & bits) == bits &&
        (REG_READ(GPIO_OUT_REG) & bits) == (1u<<SEND) && sender_high() &&
        (REG_READ(GPIO_FUNC9_OUT_SEL_CFG_REG) & select) == SIG_GPIO_OUT_IDX &&
        (REG_READ(GPIO_FUNC5_OUT_SEL_CFG_REG) & select) == SIG_GPIO_OUT_IDX &&
        (REG_READ(GPIO_FUNC15_OUT_SEL_CFG_REG) & select) == SIG_GPIO_OUT_IDX;
}
