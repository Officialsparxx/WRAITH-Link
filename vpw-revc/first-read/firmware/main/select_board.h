// SPDX-License-Identifier: GPL-3.0-or-later
// The timer profile uses no pump implementation. Its run.h hooks are in trace.h.
#pragma once
#ifdef WL_TIMER
#define PASSIVE_INPUT_ONLY
#endif
#include "board.h"
#ifdef WL_TIMER
#include "clocked.h"
static inline bool line_high(void) { return (REG_READ(GPIO_IN_REG) & (1u<<LISTEN)) != 0; }
static inline void lock_timing(void) { portDISABLE_INTERRUPTS(); }
static inline void unlock_timing(void) { portENABLE_INTERRUPTS(); }
#endif
