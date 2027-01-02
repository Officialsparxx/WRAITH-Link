// SPDX-License-Identifier: GPL-3.0-or-later
// Single fixed Mode 03 request. Collect only the first complete response fragment.
// The full exchange is timed relative to one SOF. No automatic retries.
#pragma once
#include <stdint.h>
#include <stdbool.h>

enum {
    PHASES = 41, RELEASE_US = 4104, RX_END_US = RELEASE_US + 120000,
    // J1850 Table 5 receive windows. EOF >239 us, IFS >280 us.
    // 300 us is nominal transmit separation, not the RX lower bound.
    MIN_GAP_US = 281, EOF_US = 240, MAX_EDGE_DELAY_US = 22, QUALIFY_US = 3,
    RUNNING = 0, ECHO_COMPLETE = 1, REPLY_OK = 2,
    BUSY = -1, NO_ECHO = -2, CONFLICT = -3, BAD_WIDTH = -4,
    LATE = -5, TIMER_ERROR = -6, ECHO_ONLY = -7, OTHER = -8,
    CRC_BAD = -9, INCOMPLETE = -10, INTEGRITY = -11, STUCK = -12
};

static const uint8_t query[5] = {0x68, 0x6A, 0xF1, 0x03, 0xCD};

static uint8_t j1850_crc(const uint8_t *data, int count) {
    uint8_t r = 255;
    for (int i = 0; i < count; ++i) {
        r ^= data[i];
        for (int j = 0; j < 8; ++j) r = (uint8_t)((r << 1) ^ (r & 128 ? 0x1d : 0));
    }
    return (uint8_t)(r ^ 255);
}

static int phase_width(int phase) {
    if (!phase) return 200;
    int bit = phase - 1;
    bool one = (query[bit / 8] & (0x80 >> (bit % 8))) != 0;
    return one == ((phase & 1) == 0) ? 64 : 128;
}

typedef struct {
    int phase, at, next, last, raw_at, changed, seen;
    bool raw, stable;
} Tx;

static int tx_init(Tx *s, bool busy) {
    *s = (Tx){.next = 200};
    if (busy) return BUSY;
    int total = 0;
    for (int i = 0; i < PHASES; ++i) total += phase_width(i);
    if (total != RELEASE_US || j1850_crc(query, 4) != query[4]) return INTEGRITY;
    return RUNNING;
}

static bool acceptable(int phase, int us) {
    int w = phase_width(phase);
    if (w == 200) return us >= 182 && us <= 218;
    if (w == 64) return us >= 49 && us <= 79;
    return us >= 112 && us <= 145;
}

// Each new active phase is a single pulse authorized separately by the caller.
// A passive phase cannot initiate an output. An unexpected level, bad echo,
// or missed sampling deadline ends the experiment before any next pulse.
static int tx_step(Tx *s, int us, bool level) {
    if (us < s->last || us - s->last > 8) return LATE;
    s->last = us;
    if (level != s->raw) {
        s->raw = level;
        s->raw_at = us;
    }
    bool active = !(s->phase & 1);
    if (s->raw != s->stable && us - s->raw_at >= QUALIFY_US) {
        int lag = s->raw_at - s->at;
        if (s->seen != s->phase || level != active || lag < 0 || lag > MAX_EDGE_DELAY_US)
            return CONFLICT;
        if (s->phase && !acceptable(s->phase - 1, s->raw_at - s->changed)) return BAD_WIDTH;
        s->stable = level;
        s->changed = s->raw_at;
        ++s->seen;
    }
    if (us - s->at >= MAX_EDGE_DELAY_US + QUALIFY_US && s->seen == s->phase)
        return s->phase ? CONFLICT : NO_ECHO;
    if (s->phase == PHASES) {
        if (s->seen == PHASES + 1 && !s->raw && !s->stable) return ECHO_COMPLETE;
        return RUNNING;
    }
    if (us >= s->next) {
        if (us - s->next > 4) return LATE;
        if (s->seen != s->phase + 1 || s->stable != active) return CONFLICT;
        // A high bus at the end of a passive phase vetoes the next pulse,
        // including a just-arrived high still inside the debounce interval.
        if (!active && level) return CONFLICT;
        s->at = s->next;
        if (++s->phase != PHASES) s->next += phase_width(s->phase);
    }
    return RUNNING;
}

typedef struct {
    int last, changed, edges, started, bits, discarded, crc_errors;
    bool high, frame;
    uint8_t data[11];
} Rx;

// The first later frame must match in full. No scanning past an error.
static int rx_finish(Rx *s) {
    s->frame = false;
    const int n = 11;
    if (s->bits != n * 8 || s->edges != n * 8 + 2) {
        ++s->discarded;
        return OTHER;
    }
    if (s->data[n - 1] != j1850_crc(s->data, n - 1)) {
        ++s->crc_errors;
        ++s->discarded;
        return CRC_BAD;
    }
    if (s->data[0] != 0x48 || s->data[1] != 0x6B || s->data[2] != 0x10 ||
        s->data[3] != 0x43) {
        ++s->discarded;
        return OTHER;
    }
    // Zero pairs can only pad the end. Reject duplicates and holes.
    bool padded = false;
    for (int i = 4; i <= 8; i += 2) {
        if (!s->data[i] && !s->data[i+1]) { padded = true; continue; }
        if (padded) { ++s->discarded; return OTHER; }
        for (int j = 4; j < i; j += 2) {
            if (s->data[i] == s->data[j] && s->data[i+1] == s->data[j+1]) {
                ++s->discarded;
                return OTHER;
            }
        }
    }
    return REPLY_OK;
}

static int rx_step(Rx *s, int us, bool high) {
    if (us < s->last || us - s->last > 24) return LATE;
    s->last = us;
    if (us >= RX_END_US) return s->frame ? INCOMPLETE : (s->edges ? OTHER : ECHO_ONLY);
    int held = us - s->changed;
    if (!s->high && held >= EOF_US && s->frame) {
        // A new SOF on the same sample invalidates the clean-quiet requirement.
        if (high) return OTHER;
        return rx_finish(s);
    }
    if (high == s->high) return high && held > 300 ? STUCK : RUNNING;
    s->changed = us;
    ++s->edges;
    s->high = high;
    if (!s->frame && s->edges == 1 && high && held >= MIN_GAP_US) {
        s->frame = true;
        s->started = us;
        s->bits = -1;
    } else if (s->frame && s->bits < 0 && !high && held >= 164 && held <= 239) {
        s->bits = 0;
    } else if (s->frame && s->bits >= 0 && s->bits < 11 * 8 &&
               held >= 35 && held <= 163) {
        int i = s->bits++ / 8;
        s->data[i] = (uint8_t)((s->data[i] << 1) | ((held <= 96) == !high));
    } else {
        ++s->discarded;
        return OTHER;
    }
    return RUNNING;
}
