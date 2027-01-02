// SPDX-License-Identifier: GPL-3.0-or-later
// Receive only. Time differences use unsigned subtraction across CPU wrap.
// Ignore partial, delayed, oversized and corrupted traffic. No IFR handling.
#pragma once
#include "elm.h"

typedef struct {
    uint32_t last, changed;
    unsigned ticks, bits;
    bool active, candidate, in_frame;
    uint8_t data[12];
} WlMonitor;

static inline void wl_begin(WlMonitor *r, unsigned ticks, uint32_t now, bool level) {
    *r = (WlMonitor){.last=now, .changed=now, .ticks=ticks, .active=level};
}

static inline const char *wl_watch(WlMonitor *r, WlElm *s, uint32_t now, bool level) {
    if (!s->monitor || !r->ticks || r->ticks > 240) return NULL;
    if (now - r->last > 24u*r->ticks) {
        wl_begin(r, r->ticks, now, level);
        return NULL;
    }
    r->last = now;
    uint32_t held = (now - r->changed) / r->ticks;
    if (held > 100000) r->changed = now - 100000u*r->ticks;
    const char *reply = NULL;
    if (r->in_frame && !r->active && held >= 240) {
        if (r->bits % 8 == 0) reply = wl_observed(s, r->data, r->bits / 8);
        r->in_frame = false;
    }
    if (level == r->active) return reply;
    r->changed = now;
    r->active = level;
    if (level && held >= 281) {
        r->in_frame = false;
        r->candidate = true;
    } else if (r->candidate) {
        r->candidate = false;
        if (!level && held >= 164 && held <= 239) {
            memset(r->data, 0, sizeof r->data);
            r->bits = 0;
            r->in_frame = true;
        }
    } else if (r->in_frame) {
        if (held < 35 || held > 163 || r->bits >= 8 * sizeof r->data) {
            r->in_frame = false;
        } else {
            uint8_t *p = &r->data[r->bits++ / 8];
            *p = (uint8_t)((*p << 1) | ((held <= 96) == !level));
        }
    }
    return reply;
}
